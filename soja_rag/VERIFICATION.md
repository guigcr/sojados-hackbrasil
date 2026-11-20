# Verification scope

Actual command output is authoritative.

## Executable checks

- make test covers SQLite migrations, rollback, legacy import, HTTP retries,
  robots and redirects, archive integrity, BM25 and dense-interface fixtures,
  grounded LLM tool/cache fixtures, CLI and the purged evaluator.
- Hypothesis generates document arrival sequences and tests actual retrieval cuts.
- make lint runs Ruff lint and formatting.
- make typecheck runs mypy over every package module.
- make test-integration runs real PostgreSQL migration and vector serialization.
  It requires a dedicated database and a running Docker Engine.
- docker compose config --quiet validates service configuration.

## External checks

Live source access is reported separately because robots rules and network
availability affect it. LLM calls require environment credentials and an explicitly
selected model. Mock provider responses never count as real-provider validation.

## Research interpretation

Unit/integration success establishes software behavior on the tested inputs.
It does not establish news alpha, calibrated LLM confidence, or protection from
all model pretraining contamination. Those require the subsequent research phases.

## Local execution — 2026-11-20

Environment: Python 3.14.10, uv 0.13.9.

| Check | Observed result |
|---|---|
| make test | 38 passed, 1 PostgreSQL test deselected |
| Coverage including branches | 92.48% |
| make lint | Passed lint and formatting, 29 files |
| make typecheck | Passed, 18 package modules |
| SQLite migrate + doctor | Passed, schema revision 0002 |
| Docker Compose configuration | Passed configuration validation |
| Docker Engine / PostgreSQL runtime | Socket absent; container test not executed |
| Live Farmdoc RSS/article smoke | 1 document archived; original 37 chunks |
| Live USDA ESMIS historical ingest | 35 PDF releases, zero errors, 2023-11 through 2026-10 |
| Live CFTC historical ingest | 493 new records, 3 duplicates, zero errors; 36 reference months |
| Live historical GKG smoke | One 6,168,655-byte ZIP, 3 news articles processed, zero errors |
| Full historical corpus | 536 documents, 548 source artifacts |
| Lexical indexing of newly collected corpus | 5,389 new chunks |
| Live retrieval and reprocessing | 5 current results, 0 at 2025-01-01; immutable parsed artifact created |
| Actual LLM and actual dense encoder | Not executed; provider/embedding interfaces tested with fixtures |
| USDA NASS / Export Sales live APIs | Not executed; required credentials absent |
| IBGE metadata live access | ReadTimeout; no successful live IBGE validation claimed |
| CONAB / Crop Progress / Wayback / CC-NEWS live collection | Not executed; formats tested with fixtures |
| Git commits | Not created; repository write permissions previously blocked .git/index.lock |
| GitHub Actions execution | Workflow prepared, remote execution not verified |

The first WASDE attempt used obsolete monthly USDA URLs: 35 failures and one
accepted document. This failed run remains in the audit trail. Discovery was
corrected to read the ESMIS catalog and follow its actual download links. The
second run completed without download/parsing errors. Its run ID is
814640ad-650e-4d60-a5cd-ac00962378e3.

The archive returned 35 release months for the requested 36-month interval;
2025-10 is absent from the observed catalog. This is reported as a coverage gap;
no report was fabricated and no explanation for the missing release is inferred.
The current wasde source count of 36 includes the initially accepted old-URL
copy. Canonical clustering identifies its duplicate; it is retained for audit.

CFTC run 1fe85fa9-c3e4-42c2-afa3-18df1328f12d completed with 496 seen,
493 new and 3 duplicate records. All 36 requested reference months are represented.
A COT position date is not a verified publication timestamp, and is not used as one.

GKG initially exceeded the default 5 MB response budget. Repeating with an
explicit 50 MB per-response budget succeeded. Run
c55881b2-3298-41b8-809a-245ba7010fb9 is marked partial because its three-document
limit was reached. This is a format/end-to-end smoke, not exhaustive GDELT coverage.

The quality report is generated under data/quality.json, data/quality.md and
data/quality.csv. Its low-confidence/unknown timestamp fraction is 99.44%:
this includes unknown CFTC release timestamps and USDA catalog dates with day
precision, not just estimated calendar publication dates. Backfill delivery
latencies must not be interpreted as original source feed latency.

## Phase status and acceptance gaps

| Phase | Implemented / verified | Still required |
|---|---|---|
| 1 | Typed settings, HTTP controls, normalized schema, migrations, archive, PIT checks, tests, CI | Actual PostgreSQL/vector container execution |
| 2 | Connector interfaces, private raw archive, parsing, date cascade, language/dictionary entities, unit guards, duplicate clusters, quality reports; live USDA/CFTC/GKG checks | Exhaustive three-year GDELT history, full official-source coverage, live validation of remaining formats, calibrated source reliability |
| 3 | Existing BM25 + exact dense/RRF interface and anti-leakage tests | bge-m3, reranker/MMR/decay, 100 reviewed queries and retrieval metrics |
| 4 | Grounded schema/cache interfaces and heuristic anonymization | Document-level calibrated signals, self-consistency, schema retries, real LLM calls and contamination study |
| 5 | Schema groundwork and explicit execution inputs | Audited PIT quantitative ingestion, roll rules and truncated-data equality proof |
| 6 | Purged expanding logistic evaluator, costs, descriptive same-date comparison | Full model/horizon/ablation study, bootstrap/DM/multiple tests, regime analysis and research report |
| 7 | CLI doctor, run audit trail and quality export | Scheduler, production alerts, dashboard, drift checks and operational runbook |

No phase is declared production-ready solely from fixture coverage. Backfilled
content first observed today is unavailable to earlier strict as_of decisions.
No news-alpha, calibrated probability, HFT latency or investment-performance
claim follows from these runs.

## Website integration — 2026-11-20

The real research database is connected to the Fiagro terminal and soybean page
through the Node API and the read-only Python website adapter. Source retrieval
does not invoke a model. Completed stored interpretations are checked against
the original versioned indexed excerpts, including anonymization, before display.

| Check | Observed result |
|---|---|
| Python suite after website adapter | 44 passed, 1 PostgreSQL test deselected |
| Python branch-inclusive coverage | 92.35% |
| Ruff lint/format and mypy | Passed; 19 package modules checked |
| Website Node suite | 26 passed |
| Astro check/build | 0 errors/warnings, 14 routes built |
| Real Node-to-Python call | 536 archived documents, 6 retrieved results |
| Real historical request, 2025-01-01 | 0 eligible documents, 0 results |
| Built Fiagro and soybean pages over HTTP | 200; research component present once per page |
| Actual research JSON / CSV HTTP endpoints | 200 |
| Invalid research topic | 400 |
| Actual LLM interpretation | Not generated; provider credential absent |
| Browser visual/interaction inspection | Not performed; connected browser control unavailable |

API tests also exercise pending-query deduplication, cache reuse between JSON
and CSV, a two-process concurrency bound, formula-safe CSV, error redaction and
invalid requests. Python tests prove SQLite rejects writes from the adapter,
exclude future/unverified evidence and failed runs, and reject unsupported or
expired interpretations. Follow-replay uses the start of the UTC replay day;
the current research view remains separate from historical execution.

The already-running development process on port 4321 retained its old middleware
and returned 404 for the new endpoint. Terminating that process was blocked by
the local process permissions. HTTP checks used a separate temporary Node server
on 4322. Restart the original development process with Ctrl+C and npm run dev
to activate the new API on the user's existing port. The temporary test server
is stopped after verification. No production deployment is claimed.
