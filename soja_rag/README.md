# Soja RAG — temporal research pipeline

Research pipeline for soybean news. This revision fixes the MVP's temporal and
storage defects, establishes the Phase 1 foundation, and adds Phase 2 ingestion. It does not establish
predictive value from news.

## Install and verify

Python 3.12 or later. Local validation uses Python 3.14. Docker uses Python 3.12.

    cd soja_rag
    make setup
    make test
    make lint
    make typecheck
    make migrate
    make doctor

uv.lock fixes resolved versions and hashes, including optional dependency groups.
The default lexical backend runs offline after dependency installation.
Test coverage includes branches and must reach 80% over the entire package.
Tests of remote HTTP and LLM behavior use explicit fixtures. They do not measure
a provider's uptime, embedding quality, or financial forecasting accuracy.

Settings come from SOJA_* environment variables. The .env.example lists examples;
the CLI does not implicitly read a dotenv file. SOJA_DATABASE_URL defaults to
the package's data/soja-v2.db. Secrets are excluded from run configurations.

## PostgreSQL / pgvector

With Docker Engine running, generate a local database password in the shell:

    export SOJA_POSTGRES_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
    docker compose up --build

The database starts with a healthcheck, a one-shot service runs Alembic, and the
health service verifies the migrated schema. Successful migration and health
containers exit with code zero; the database keeps running. The database volume
persists across restarts. Preserve the password in your runtime environment
when reconnecting to an existing volume.

For host-side integration tests against this dedicated development database:

    export SOJA_TEST_DATABASE_URL="postgresql+psycopg://sojarag:${SOJA_POSTGRES_PASSWORD}@localhost:5433/sojarag"
    make test-integration

For host-side CLI access:

    export SOJA_DATABASE_URL="$SOJA_TEST_DATABASE_URL"
    make doctor

Never direct integration tests at a production database. The integration suite
writes test documents. Local Docker execution remains unverified when the engine
is unavailable. CI contains the PostgreSQL/vector integration job.

## Collect and retrieve

    .venv/bin/sojarag collect
    .venv/bin/sojarag index
    .venv/bin/sojarag stats
    .venv/bin/sojarag search "seca soja" --as-of 2026-11-20T12:00:00Z

Collection applies domain rate limits, robots policies on redirect targets,
bounded retries and response limits. Robots failures are surfaced as errors.
The collector retries transient transport errors and 429/5xx responses within a
finite budget. It does not bypass robots or substitute scraped content on a
disallowed URL.

RSS payloads and accepted article bytes are archived by SHA-256. Article versions
have distinct content hashes and first-seen timestamps. New versions of an old URL
are retained. Index writes and their document associations share one transaction.

For prospective data:

    available_ts = max(first_seen_at, published_at)

When publication is absent or unusable, availability starts at first observation.
RSS update timestamps are never silently used as publication dates. Dates are UTC.
Retrieval requires a timezone-aware as_of and filters both availability and
first observation. Backfilled publication timestamps alone do not make old news
eligible for a historical decision.

The default backend uses BM25. To enable the existing multilingual encoder:

    .venv/bin/uv sync --locked --group dev --extra dense
    export SOJA_EMBED_BACKEND=dense
    .venv/bin/sojarag index

Pin SOJA_EMBED_REVISION to a model revision for a reproducible dense experiment.
Index identity includes backend, model, revision and chunking configuration.
Dense retrieval currently uses exact cosine ranking with BM25/RRF after temporal
filtering. PostgreSQL stores vectors natively, while SQLite stores lists.
ANN indexes, bge-m3 evaluation and cross-encoder reranking belong to Phase 3.

## Historical ingestion and source catalog

    .venv/bin/sojarag ingest --source wasde --start 2023-11-01 --end 2026-10-31
    .venv/bin/sojarag ingest --source cftc_soybeans --start 2023-11-01 --end 2026-10-31
    .venv/bin/sojarag quality --start 2023-11-01 --end 2026-10-31 --output data/quality.json
    .venv/bin/sojarag reprocess DOCUMENT_ID

The quality command writes JSON, Markdown and a monthly CSV. It reports publication
coverage separately from first observation, date provenance, near duplicates,
languages and failed/partial runs. It describes the whole current corpus; monthly
grids are bounded to the requested reporting interval. Per-source publication
coverage avoids confusing an unrelated document with source coverage.

Sources in sources.yaml use a common typed interface:

| Source | Implementation | External requirements |
|---|---|---|
| RSS | Published timestamps, versioned article collection | Accessible publisher and robots policy |
| Sitemaps / CONAB | Bounded XML/HTML discovery and PDF parsing | Accessible catalog; inspect coverage |
| USDA WASDE / Crop Progress | ESMIS release dates and paginated PDF archive | Public USDA archive |
| GDELT DOC | Bounded recent article list | Rolling API window, not a three-year archive |
| GDELT GKG | Date-filtered rows from an explicit historical ZIP | File URL and sufficient download budget |
| Wayback | CDX capture discovery | Archive availability and robots policy |
| CC-NEWS | Streaming local WARC records, capture-date filter | A previously downloaded WARC file |
| CFTC COT | Annual disaggregated futures ZIP, soybean rows | Public CFTC archive |
| IBGE | Official aggregate JSON, preserved observed vintage | Explicit aggregate query URL |
| NASS Quick Stats | Soybean API query | USDA_NASS_API_KEY environment variable |
| USDA Export Sales | Annual soybean export records | USDA_FAS_API_KEY environment variable |

Use --catalog with a YAML file containing the same sources schema for a custom
GKG, sitemap, Wayback, CC-NEWS or IBGE request. USDA API secrets are read from the
environment, removed from persisted request URLs, and forbidden in source YAML.
An HTTP 200 with an upstream error object does not count as usable NASS/GDELT/FAS data.

Raw responses are archived before parsing, including discovery responses and
responses whose parsing fails. Reprocessing verifies the raw hash and creates a
new parsed artifact without changing original document timestamps or the index.
Alembic revision 0002 adds discovery provenance, processing metadata and duplicate
fingerprints. The doctor command rejects an outdated schema.

Publication extraction checks JSON-LD, HTML publication metadata, URL dates and
RSS/catalog dates. A date without a time zone is flagged as assumed UTC with lower
confidence; an update date is stored separately. Historical archive captures and
GDELT observation dates are metadata, never substituted for publication dates.
Backfills collected today retain today's first_seen_at. They are not retrospectively
eligible for historical decisions.

Language detection supports PT/EN/ES. Entity extraction uses a deterministic
commodity-specific dictionary, not a trained general NER model. Unit conversion
requires nearby soybean context for bushel / 60 kg sack conversion, preserves
ambiguous quantities without normalization, and skips ambiguous numeric separators.
Mixed-commodity documents require review before quantitative
use. Source reliability values are uncalibrated research priors; observed backfill
latency is not a measurement of the original feed's delivery latency.

Exact URL/content duplicates are idempotent. MinHash/LSH proposes near duplicates;
Jaccard verification at 0.85 forms canonical clusters. Retrieval admits only one
eligible version per cluster. This threshold still needs empirical evaluation.
A run that hits its document limit is marked partial conservatively; a bounded
sample is not reported as an exhaustive backfill. The ingest command returns
exit code 2 for an incomplete run, so automation can detect it.

For large GKG/CFTC responses, explicitly set SOJA_MAX_BYTES to an approved per-file
budget. The default is 5 MB, and expanded ZIP members are bounded as well.
Collecting the entire three-year GKG corpus requires a storage/transfer budget or
BigQuery access; one sampled ZIP does not satisfy that acceptance criterion.

## Legacy data

    .venv/bin/sojarag import-legacy /absolute/path/to/original/soja.db

The source database is opened read-only. Document import is transactional and
repeatable. Raw legacy HTML must be present under its adjacent raw/ directory;
missing evidence aborts the transaction. Migrated documents are marked
temporal_verified=false and excluded from strict historical retrieval.
Their original first-seen and publication timestamps are retained, and
availability is conservatively recomputed.

Legacy signal rows remain preserved in the original source database. They are
not silently assigned to new model/prompt experiments. Regenerate signals into
versioned runs. Chroma vectors must be rebuilt under the versioned index.

## LLM extraction

Supply ANTHROPIC_API_KEY through the environment and configure the model's
documented cutoff:

    export SOJA_LLM_CUTOFF=2026-06
    .venv/bin/sojarag signals --start 2026-11-20 --end 2026-11-20

The response uses a structured tool schema. Confidence is validated to [0,1].
Directional results require exact quote evidence in the provided excerpts.
Responses and token counts are cached under a hash of the prompt, schema, model,
cutoff, context and generation parameters. New experiments have distinct run IDs.
Historical days use 23:59:59 UTC. Today uses the current observed timestamp,
and future sessions are rejected. Downstream execution must occur later.

Historical extraction defaults to heuristic date/proper-name masking. This is an
initial protection, not a demonstrated contamination defense. Calibration,
self-consistency, event-level extraction and no-context contamination benchmarks
remain Phase 4 work. No calibrated-confidence claim is made. Invalid tool outputs
or unsupported citations fail explicitly. The SDK retries transient provider
errors; schema failures are surfaced. The request budget is conservative and
does not claim monetary billing precision. The --force flag creates an explicit replicate identifier in a new request,
preserving the original cached response. Model/context/schema versions also
determine cache identity.

## Honest evaluation

The old implicit join between end-of-day news and same-day close entry has been
removed. Evaluation now takes a CSV with explicit:

- decision_at, execution_at, exit_at: timezone-aware timestamps
- entry_price, exit_price: positive prices for the intended contract
- feature columns already available at decision time

    .venv/bin/sojarag model --prices research.csv --features ret1 ret5 vol20 --output evaluation.json

Training is expanding, with label-end purging and a one-calendar-day embargo.
Standardization is fit only on training rows. One-class training windows work.
Each independent trade pays entry and exit costs, default 10 bps per side;
overlapping trades require a separate capital-allocation model and are rejected.
Execution fields and targets are prohibited as features.
Caller-supplied feature provenance still requires independent auditing.

This foundation uses regularized logistic regression. The former LightGBM/yfinance
dependencies are optional under market; they are not needed for core tests.
The former automatic continuous-contract download and calendar-date join are
intentionally replaced by explicit execution inputs.

To compare a completed signal run on the same evaluation dates:

    .venv/bin/sojarag model --prices research.csv --features ret1 ret5 vol20 --news-run SIGNAL_RUN_ID --output comparison.json

The run identifier comes from the signals command. News features select only
signals available at each decision, expire after five days, and use zero when
no eligible signal exists. The comparison is descriptive; significance and
contamination evaluation remain pending.

The report records input hashes, package versions and assumptions. Synthetic tests
verify the evaluator, not strategy performance. A validated news-vs-baseline study,
feature-store truncation proofs, contract-roll rules, horizons 1/5/20, ablations,
bootstrap inference and multiple-testing correction remain Phases 5–6.

## Operational limits

- Phase 2 connector formats are implemented; exhaustive historical coverage and
  general-purpose multilingual NER are not claimed. See VERIFICATION.md.
- Raw article bytes are private research artifacts; do not redistribute them.
- This collector processes trusted configured feeds, not public URL submissions.
- Distributed worker coordination and cross-process source throttling remain
  deployment work. Run one collection worker per database for now.
- Logs expose error classes without provider exception strings or credentials.
- No paid API call, remote model download or market-data entitlement is assumed.
- No production deployment or financial-performance claim follows from passing tests.
