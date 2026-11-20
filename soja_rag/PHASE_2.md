# Phase 2 delivery — robust ingest and historical evidence

Date: 2026-11-20. Scope: soja_rag research package.

## Decisions and trade-offs

- Keep the Phase 1 SQLite/PostgreSQL interface and add frozen Alembic revision 0002.
- Archive each accepted response before parsing. Store discovery provenance as well
  as article bytes, and preserve original run/document timestamps during reprocessing.
- Discover USDA historical PDFs from ESMIS instead of guessing obsolete URLs.
- Prefer conservative timestamp uncertainty over invented release times. Original
  publication, archive capture, report reference period and pipeline observation
  are distinct facts.
- Use deterministic language detection, dictionary entities and MinHash/LSH plus
  Jaccard verification. These are auditable first implementations, not empirically
  validated substitutes for a multilingual NER/retrieval benchmark.
- Keep all remote collectors bounded by document/page/response-size budgets and
  robots policies. A limit hit is an incomplete run with CLI exit code 2.

## Delivered

Typed source catalog; RSS/sitemap/HTML catalog, USDA ESMIS, GDELT DOC/GKG,
Wayback CDX, local CC-NEWS WARC, CFTC, IBGE aggregate, NASS and FAS connectors.
Immutable content-addressed raw archive; HTML/PDF/JSON parsing; publication-date
cascade; language/entities/guarded units; exact/near-duplicate canonical clusters;
reprocessing without refetching; quality JSON/Markdown/monthly CSV; source and
reference-period coverage; explicit failure manifests; migration-head health check.

## Executed validation

38 tests passed, 92.48% branch-inclusive coverage; Ruff and mypy passed.
SQLite migration and doctor passed. Compose configuration validated.
The Docker Engine socket is absent, so PostgreSQL runtime acceptance is untested.

Live collection produced 35 WASDE PDF releases and 493 new CFTC records over
2023-11 through 2026-10. CFTC covers 36 reference months; USDA has a recorded
2025-10 catalog gap. A single historical GKG ZIP produced three news articles.
The corpus, including prior smoke data, contains 536 documents and 548 raw
source artifacts. Indexing added 5,389 lexical chunks.

The initial failed WASDE URLs and oversized GKG attempt remain in the audit trail.
See VERIFICATION.md for run IDs, exact scope and distinctions between fixtures
and external tests. Raw copyrighted content remains private and is not redistributed.

## Run

    cd soja_rag
    make test
    make lint
    make typecheck
    make migrate
    make doctor
    .venv/bin/sojarag ingest --source wasde --start 2023-11-01 --end 2026-10-31
    .venv/bin/sojarag ingest --source cftc_soybeans --start 2023-11-01 --end 2026-10-31
    .venv/bin/sojarag index
    .venv/bin/sojarag quality --start 2023-11-01 --end 2026-10-31 --output data/quality.json

API credentials belong only in the runtime environment. Optional connector keys:
USDA_NASS_API_KEY and USDA_FAS_API_KEY. Real LLM use additionally requires a
provider credential and an explicitly documented model/cutoff/budget.

## Acceptance limits and remaining decisions

Phase 2 is not declared fully accepted: the three-year GDELT corpus and complete
live official-source coverage have not been collected. A GKG smoke does not prove
exhaustiveness. IBGE live metadata timed out. NASS/FAS credentials are absent;
CONAB, Crop Progress, Wayback and CC-NEWS have fixture validation only.

The remaining external decisions are GDELT storage/transfer or BigQuery budget,
USDA credential availability, and the LLM/provider spending limit. No spending or
paid feed is assumed. PostgreSQL needs a running local/container service.

Backfilled documents keep actual current first-seen timestamps. These files do
not become an honest three-year historical news feature set merely because old
publication dates are known. Historical release vintages and their evidence must
be audited before relaxing that policy. CFTC reference dates must not substitute
for release timestamps. Source priors and observed backfill latencies are not
calibrated confidence or historical feed performance.

Subsequent phases still require reviewed retrieval queries, actual LLM
calibration/contamination tests, an audited quantitative feature store, statistical
news-vs-baseline research, and operational scheduling/alerts/dashboard. Passing
software tests does not establish a predictive edge.
