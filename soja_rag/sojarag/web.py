"""Read-only website adapter. Never collects data or invokes a provider."""

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from .config import THEMES, Settings
from .db import Chunk, Document, Run, Signal, engine, transaction
from .index import index_version
from .migrate import schema_head
from .retrieve import retrieve
from .signals import anonymize
from .temporal import epoch

TOPICS = {
    "oferta_eua": "US supply & USDA",
    "clima_brasil": "Brazil weather",
    "clima_argentina": "Argentina weather",
    "demanda_china": "China demand",
    "politica_comercial": "Trade policy",
    "cambio_brl": "BRL & export basis",
    "biodiesel_oleo": "Biodiesel & crush",
}


def iso(value: float | None) -> str | None:
    return datetime.fromtimestamp(value, UTC).isoformat() if value is not None else None


def read_settings(settings: Settings) -> Settings:
    url = make_url(settings.database_url.get_secret_value())
    if url.drivername == "sqlite":
        if not url.database or not Path(url.database).is_file():
            raise RuntimeError("research_database_unavailable")
        location = quote(str(Path(url.database).resolve()), safe="/")
        return settings.model_copy(
            update={"database_url": SecretStr("sqlite:///file:" + location + "?mode=ro&uri=true")}
        )
    return settings


def saved_signal(session: Any, theme: str, cutoff: float, custom_query: bool) -> dict[str, Any]:
    if custom_query:
        return {"state": "query_only"}
    row = session.execute(
        select(Signal, Run)
        .join(Run, Signal.run_id == Run.id)
        .where(
            Signal.theme == theme,
            Signal.as_of <= cutoff,
            Run.status == "completed",
            Run.kind == "signals",
        )
        .order_by(Signal.as_of.desc(), Run.created_at.desc())
        .limit(1)
    ).first()
    if row is None:
        return {"state": "not_generated" if os.environ.get("ANTHROPIC_API_KEY") else "unconfigured"}
    signal, run = row
    if cutoff - signal.as_of > 5 * 86400:
        return {"state": "expired", "asOf": iso(signal.as_of)}
    if not 0 <= signal.confidence <= 1 or signal.direction not in (-1, 0, 1):
        return {"state": "unverified"}
    if not signal.evidence:
        return {
            "state": "insufficient_evidence"
            if signal.confidence == 0 and signal.direction == 0
            else "unverified"
        }
    try:
        signal_index = index_version(Settings.model_validate(run.config))
    except ValueError:
        return {"state": "unverified"}
    evidence = []
    for citation in signal.evidence:
        doc = session.get(Document, citation.get("doc_id"))
        if (
            doc is None
            or not doc.temporal_verified
            or doc.available_ts > signal.as_of
            or doc.first_seen_at > signal.as_of
        ):
            return {"state": "unverified"}
        contexts = session.scalars(
            select(Chunk.text).where(Chunk.doc_id == doc.id, Chunk.index_version == signal_index)
        ).all()
        if run.manifest.get("anonymous", True):
            contexts = [anonymize(context) for context in contexts]
        excerpt = citation.get("quote", "")
        if not excerpt or not any(excerpt in context for context in contexts):
            return {"state": "unverified"}
        evidence.append({"docId": doc.id, "quote": excerpt, "source": doc.source, "url": doc.url})
    if signal.direction != 0 and not evidence:
        return {"state": "unverified"}
    return {
        "state": "available",
        "direction": "up"
        if signal.direction > 0
        else "down"
        if signal.direction < 0
        else "neutral",
        "confidence": signal.confidence,
        "summary": signal.summary,
        "asOf": iso(signal.as_of),
        "model": signal.model,
        "anonymous": run.manifest.get("anonymous", True),
        "evidence": evidence,
    }


def snapshot(
    settings: Settings,
    query: str = "",
    theme: str = "oferta_eua",
    as_of: datetime | None = None,
    k: int = 6,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    if theme not in THEMES or not 1 <= k <= 12 or len(query) > 400:
        raise ValueError("Invalid theme, query length or result count")
    cutoff = epoch(as_of or now)
    if cutoff > now.timestamp():
        raise ValueError("The research cutoff cannot be in the future")
    query = query.strip()
    selected_query = query or THEMES[theme]
    readonly = read_settings(settings)
    db = engine(readonly)
    try:
        with transaction(db) as session:
            from sqlalchemy import text

            revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            if revision != schema_head():
                raise RuntimeError("research_schema_outdated")
            matches = retrieve(selected_query, as_of or now, k=k, settings=readonly)
            items = []
            for match in matches:
                doc = session.get(Document, match["doc_id"])
                if doc is None:
                    continue
                items.append(
                    {
                        "docId": doc.id,
                        "title": doc.title,
                        "source": doc.source,
                        "url": doc.url,
                        "excerpt": match["text"],
                        "score": match["score"],
                        "publishedAt": iso(doc.published_at),
                        "firstSeenAt": iso(doc.first_seen_at),
                        "availableAt": iso(doc.available_ts),
                        "dateOrigin": doc.date_origin,
                        "language": doc.lang,
                        "referencePeriod": doc.processing.get("reference_month")
                        or doc.processing.get("report_date"),
                    }
                )
            eligible = session.scalar(
                select(func.count())
                .select_from(Document)
                .where(
                    Document.temporal_verified.is_(True),
                    Document.available_ts <= cutoff,
                    Document.first_seen_at <= cutoff,
                    Document.available_ts >= cutoff - 7 * 86400,
                    select(Chunk.id)
                    .where(
                        Chunk.doc_id == Document.id, Chunk.index_version == index_version(readonly)
                    )
                    .exists(),
                )
            )
            return {
                "version": 1,
                "generatedAt": now.isoformat(),
                "asOf": iso(cutoff),
                "mode": "historical" if as_of else "latest",
                "query": selected_query,
                "theme": theme,
                "topics": [{"id": key, "label": label} for key, label in TOPICS.items()],
                "corpus": {
                    "documents": session.scalar(select(func.count()).select_from(Document)),
                    "sources": session.scalar(select(func.count(func.distinct(Document.source)))),
                    "latestObservationAt": iso(
                        session.scalar(select(func.max(Document.first_seen_at)))
                    ),
                },
                "eligibleDocuments": eligible,
                "items": items,
                "signal": saved_signal(session, theme, cutoff, bool(query)),
                "backend": readonly.embed_backend,
                "refreshSeconds": 30,
            }
    finally:
        db.dispose()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", default="")
    parser.add_argument("--theme", default="oferta_eua")
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    args = parser.parse_args()
    try:
        print(
            json.dumps(snapshot(Settings(), args.query, args.theme, args.as_of), ensure_ascii=False)
        )
        return 0
    except ValueError:
        print(json.dumps({"error": "invalid_research_request"}))
    except Exception:
        # Database/provider exception messages can contain credentials; never expose them.
        print(json.dumps({"error": "research_not_ready"}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
