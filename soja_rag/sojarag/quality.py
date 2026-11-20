import csv
import json
import re
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .config import Settings
from .db import Document, Run, SourceArtifact, engine, transaction


def quality_report(settings: Settings, start: date, end: date, output: Path) -> dict[str, Any]:
    if end < start:
        raise ValueError("Invalid report interval")
    db = engine(settings)
    try:
        with transaction(db) as session:
            docs = session.scalars(select(Document)).all()
            runs = session.scalars(select(Run).where(Run.kind == "ingest")).all()
            artifacts = session.scalars(select(SourceArtifact)).all()
            months = []
            current = start.replace(day=1)
            while current <= end:
                months.append(current.strftime("%Y-%m"))
                current = date(current.year + current.month // 12, current.month % 12 + 1, 1)
            published: Counter[str] = Counter()
            observed: Counter[str] = Counter()
            estimated = 0
            latencies: dict[str, list[float]] = {}
            per_source: dict[str, Counter[str]] = {}
            reference: dict[str, Counter[str]] = {}
            for doc in docs:
                observed[datetime.fromtimestamp(doc.first_seen_at, UTC).strftime("%Y-%m")] += 1
                if doc.published_at:
                    month = datetime.fromtimestamp(doc.published_at, UTC).strftime("%Y-%m")
                    published[month] += 1
                    per_source.setdefault(doc.source, Counter())[month] += 1
                if doc.date_confidence < 0.7:
                    estimated += 1
                period = (
                    doc.processing.get("reference_month")
                    or doc.processing.get("report_date", "")[:7]
                )
                if re.fullmatch(r"\d{4}-\d{2}", period):
                    reference.setdefault(doc.source, Counter())[period] += 1
                latency = doc.processing.get("publication_latency_seconds")
                if latency is not None:
                    latencies.setdefault(doc.source, []).append(latency)
            canonical = {doc.cluster_id or doc.id for doc in docs}
            result: dict[str, Any] = {
                "generated_at": datetime.now(UTC).isoformat(),
                "documents": len(docs),
                "estimated_date_fraction": estimated / len(docs) if docs else None,
                "cluster_duplicate_fraction": 1 - len(canonical) / len(docs) if docs else None,
                "publication_coverage_by_month": {month: published[month] for month in months},
                "first_seen_coverage_by_month": {month: observed[month] for month in months},
                "sources": dict(Counter(doc.source for doc in docs)),
                "publication_coverage_by_source": {
                    source: {month: counts[month] for month in months}
                    for source, counts in per_source.items()
                },
                "date_provenance": dict(Counter(doc.date_origin for doc in docs)),
                "reference_period_coverage_by_source": {
                    source: {month: counts[month] for month in months}
                    for source, counts in reference.items()
                },
                "languages": dict(Counter(doc.lang for doc in docs)),
                "mean_observed_latency_seconds": {
                    source: sum(values) / len(values) for source, values in latencies.items()
                },
                "source_artifacts": len(artifacts),
                "failed_or_partial_runs": [
                    {"id": run.id, "status": run.status, "manifest": run.manifest}
                    for run in runs
                    if run.status != "completed"
                ],
                "missing_publication_months": [month for month in months if not published[month]],
                "interpretation": "Publication coverage is descriptive. Strict PIT availability begins at actual observation; archived publication dates do not prove historical content availability.",
            }
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
            with output.with_suffix(".csv").open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["month", "published_documents", "first_seen_documents"])
                writer.writerows((month, published[month], observed[month]) for month in months)
            markdown = output.with_suffix(".md")
            markdown.write_text(
                "# Ingestion quality\n\n"
                f"Documents: {len(docs)}. Raw discovery artifacts: {len(artifacts)}.\n\n"
                "| Month | Published documents | First observed |\n|---|---:|---:|\n"
                + "\n".join(
                    f"| {month} | {published[month]} | {observed[month]} |" for month in months
                )
                + "\n\n"
                + result["interpretation"]
                + f"\n\nEstimated or unknown dates: {estimated}/{len(docs)}. "
                + f"Cluster duplicate fraction: {result['cluster_duplicate_fraction']}.\n\n"
                + "This report describes the current corpus, not historical feed latency. "
                + "Backfills retain actual observation times; missing months are explicit.\n"
                + "\n"
            )
            return result
    finally:
        db.dispose()
