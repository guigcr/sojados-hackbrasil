"""Versioned ingest, deterministic reprocessing and canonical duplicate clustering."""

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from .archive import store_raw
from .config import Settings
from .connectors import Candidate, Connector, DiscoveryArtifact, SourceSpec
from .db import (
    Document,
    DocumentEntity,
    Entity,
    Fingerprint,
    FingerprintBand,
    Run,
    SourceArtifact,
    engine,
    new_run,
    transaction,
)
from .enrich import (
    PARSER_VERSION,
    bands,
    detect_language,
    entities,
    parse_bytes,
    publication_date,
    quantities,
    shingles,
    signature,
)
from .http import Fetcher, FetchError
from .temporal import available_at, epoch


def cluster_document(session: Session, doc: Document) -> None:
    values = shingles(doc.text)
    encoded = signature(values)
    bucket_keys = bands(encoded)
    candidates = session.scalars(
        select(FingerprintBand.doc_id).where(FingerprintBand.key.in_(bucket_keys))
    ).all()
    exact = session.scalars(
        select(Document).where(Document.content_hash == doc.content_hash, Document.id != doc.id)
    ).all()
    possible = [other.id for other in exact] + list(set(candidates))
    canonical = doc.id
    for candidate_id in sorted(set(possible)):
        other = session.get(Document, candidate_id)
        fingerprint = session.get(Fingerprint, candidate_id)
        if other is None or other.first_seen_at > doc.first_seen_at:
            continue
        if other.content_hash == doc.content_hash:
            canonical = other.cluster_id or other.id
            break
        if fingerprint:
            previous = set(fingerprint.shingles)
            similarity = len(values & previous) / max(1, len(values | previous))
            if similarity >= 0.85:
                canonical = other.cluster_id or other.id
                break
    doc.cluster_id = canonical
    session.add(Fingerprint(doc_id=doc.id, signature=encoded, shingles=sorted(values)))
    session.add_all(
        [FingerprintBand(doc_id=doc.id, position=i, key=key) for i, key in enumerate(bucket_keys)]
    )


def save_candidate(
    session: Session,
    candidate: Candidate,
    raw: bytes,
    media_type: str,
    source: SourceSpec,
    settings: Settings,
    run_id: str,
    observed: datetime,
) -> str:
    raw_hash, raw_path = store_raw(settings.data_dir / "raw", raw)
    text, parsed_type = parse_bytes(raw, media_type)
    if len(text.strip()) < 40:
        raise ValueError("Parsed document has fewer than 40 characters")
    digest = hashlib.sha256((candidate.title + "\n" + text).encode()).hexdigest()
    existing = session.scalar(
        select(Document).where(Document.url == candidate.url, Document.content_hash == digest)
    )
    if existing:
        return "duplicate"
    pub = publication_date(
        raw.decode("utf-8", errors="replace") if parsed_type == "text/html" else "",
        candidate.url,
        candidate.published,
    )
    language, confidence = detect_language(text)
    processing = {
        **candidate.metadata,
        "media_type": parsed_type,
        "language_confidence": confidence,
        "date_precision": pub.precision,
        "updated_at": pub.updated_at,
        "source_reliability_prior": source.reliability,
        "publication_latency_seconds": max(0, (observed - pub.value).total_seconds())
        if pub.value
        else None,
        "quantity_observations": quantities(text),
        "parser": PARSER_VERSION,
    }
    doc = Document(
        url=candidate.url,
        title=candidate.title,
        source=source.name,
        lang=language,
        published_at=epoch(pub.value) if pub.value else None,
        first_seen_at=epoch(observed),
        available_ts=available_at(pub.value, observed),
        date_origin=pub.origin,
        date_confidence=pub.confidence,
        content_hash=digest,
        raw_hash=raw_hash,
        raw_path=raw_path,
        text=text,
        parser_version=PARSER_VERSION,
        run_id=run_id,
        processing=processing,
    )
    session.add(doc)
    session.flush()
    cluster_document(session, doc)
    for kind, name in entities(text):
        entity = session.scalar(select(Entity).where(Entity.kind == kind, Entity.name == name))
        if entity is None:
            entity = Entity(kind=kind, name=name)
            session.add(entity)
            session.flush()
        session.add(DocumentEntity(doc_id=doc.id, entity_id=entity.id))
    return "new"


def ingest(
    source: SourceSpec, start: date, end: date, settings: Settings, fetcher: Fetcher | None = None
) -> dict[str, Any]:
    db = engine(settings)
    http = fetcher or Fetcher(settings)
    stats: dict[str, Any] = {"seen": 0, "new": 0, "duplicate": 0, "errors": 0, "failures": []}
    with transaction(db) as session:
        created_run = new_run(session, "ingest", settings)
        run_id = created_run.id
        created_run.manifest = {
            **created_run.manifest,
            "source": source.model_dump(mode="json"),
            "requested_start": start.isoformat(),
            "requested_end": end.isoformat(),
        }

    def archive_artifact(artifact: DiscoveryArtifact) -> None:
        digest, path = store_raw(settings.data_dir / "raw", artifact.content)
        with transaction(db) as session:
            session.add(
                SourceArtifact(
                    run_id=run_id,
                    source=source.name,
                    url=artifact.url,
                    observed_at=epoch(artifact.observed_at),
                    raw_hash=digest,
                    raw_path=path,
                    media_type=artifact.media_type,
                )
            )

    connector = Connector(source, http, on_artifact=archive_artifact)
    try:
        try:
            for candidate in connector.discover(start, end):
                if stats["seen"] >= source.limit:
                    stats["truncated"] = True
                    break
                stats["seen"] += 1
                try:
                    if candidate.raw is None:
                        response = http.get(candidate.url)
                        raw, media = (
                            response.content,
                            response.headers.get("content-type", candidate.media_type),
                        )
                    else:
                        raw, media = candidate.raw, candidate.media_type
                    observed = datetime.now(UTC)
                    connector.record(DiscoveryArtifact(candidate.url, raw, media, observed))
                    with transaction(db) as session:
                        outcome = save_candidate(
                            session, candidate, raw, media, source, settings, run_id, observed
                        )
                    stats[outcome] += 1
                except (FetchError, ValueError) as exc:
                    stats["errors"] += 1
                    stats["failures"].append(
                        {
                            "url": candidate.url,
                            "error_type": type(exc).__name__,
                            "detail": str(exc)
                            if isinstance(exc, FetchError)
                            else "Document parsing or schema validation failed; inspect archived response",
                        }
                    )
        except (FetchError, ValueError) as exc:
            stats["errors"] += 1
            stats["failures"].append(
                {
                    "stage": "discovery",
                    "error_type": type(exc).__name__,
                    "detail": str(exc)
                    if isinstance(exc, FetchError)
                    else "Discovery schema or configuration failed; inspect archived response and source settings",
                }
            )
        with transaction(db) as session:
            stats["limit_reached"] = stats["seen"] >= source.limit
            run = session.get(Run, run_id)
            if run:
                run.status = "partial" if stats["errors"] or stats["limit_reached"] else "completed"
                run.manifest = {
                    **run.manifest,
                    **stats,
                    "source": source.model_dump(mode="json"),
                    "requested_start": start.isoformat(),
                    "requested_end": end.isoformat(),
                }
        return {"run_id": run_id, **stats}
    except Exception:
        with transaction(db) as session:
            run = session.get(Run, run_id)
            if run:
                run.status = "failed"
        raise
    finally:
        if fetcher is None:
            http.close()
        db.dispose()


def load_source(path: Path, name: str) -> SourceSpec:
    records = yaml.safe_load(path.read_text())["sources"]
    selected = [record for record in records if record["name"] == name]
    if len(selected) != 1:
        raise ValueError("Select one source name from the source catalog")
    return SourceSpec.model_validate(selected[0])


def reprocess(doc_id: str, settings: Settings) -> dict[str, Any]:
    db = engine(settings)
    try:
        with transaction(db) as session:
            doc = session.get(Document, doc_id)
            if doc is None:
                raise ValueError("Unknown document")
            raw = Path(doc.raw_path).read_bytes()
            if hashlib.sha256(raw).hexdigest() != doc.raw_hash:
                raise ValueError("Raw archive failed integrity verification")
            text, media = parse_bytes(raw, doc.processing.get("media_type", "text/html"))
            # Return a new parsed artifact; the original document and timestamps are immutable.
            payload = {
                "doc_id": doc.id,
                "parser": PARSER_VERSION,
                "media_type": media,
                "text": text,
                "raw_hash": doc.raw_hash,
                "available_ts": doc.available_ts,
            }
            digest, path = store_raw(
                settings.data_dir / "parsed", json.dumps(payload, sort_keys=True).encode()
            )
            return {"doc_id": doc.id, "parsed_hash": digest, "path": path}
    finally:
        db.dispose()
