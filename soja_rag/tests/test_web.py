import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from sojarag.db import Signal, engine, new_run, transaction
from sojarag.index import index_new
from sojarag.signals import anonymize
from sojarag.web import main, read_settings, snapshot
from tests.conftest import add_document

NOW = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=1)
BODY = "Brazil soybean drought affects soybean supply and stocks. USDA export demand increased."


def seeded(settings):
    doc_id = add_document(settings, text=BODY, seen=NOW.timestamp() - 100)
    add_document(settings, text=BODY + " Future evidence", seen=NOW.timestamp() + 10000)
    add_document(
        settings,
        text=BODY + " Unverified evidence",
        seen=NOW.timestamp() - 200,
        temporal_verified=False,
    )
    index_new(settings=settings)
    return doc_id


def signal_row(
    settings,
    doc_id,
    *,
    status="completed",
    offset=-10,
    quote=BODY,
    anonymous=False,
    direction=1,
    confidence=0.7,
):
    db = engine(settings)
    try:
        with transaction(db) as session:
            run = new_run(session, "signals", settings)
            run.status = status
            run.manifest = {**run.manifest, "anonymous": anonymous}
            row = Signal(
                run_id=run.id,
                as_of=NOW.timestamp() + offset,
                theme="oferta_eua",
                direction=direction,
                confidence=confidence,
                summary="Supply context",
                evidence=[{"doc_id": doc_id, "quote": quote}] if quote else [],
                model="fixture-model",
                request_hash=run.id,
            )
            session.add(row)
            return run.id
    finally:
        db.dispose()


def test_web_readonly_temporal_retrieval_and_custom_query(settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    doc_id = seeded(settings)
    data = snapshot(settings, as_of=NOW)
    assert data["version"] == 1 and data["eligibleDocuments"] == 1
    assert [item["docId"] for item in data["items"]] == [doc_id]
    assert data["items"][0]["firstSeenAt"] and "raw_path" not in json.dumps(data)
    assert data["signal"]["state"] == "unconfigured"
    earlier = snapshot(settings, as_of=NOW - timedelta(days=10))
    assert earlier["items"] == [] and earlier["eligibleDocuments"] == 0
    assert snapshot(settings, query="soybean", as_of=NOW)["signal"]["state"] == "query_only"
    readonly = engine(read_settings(settings))
    try:
        with pytest.raises(OperationalError), transaction(readonly) as session:
            session.execute(text("UPDATE documents SET title='modified'"))
    finally:
        readonly.dispose()


def test_web_only_serves_completed_grounded_signals(settings):
    doc_id = seeded(settings)
    signal_row(settings, doc_id)
    signal_row(settings, doc_id, status="failed", offset=-1, quote="fake")
    data = snapshot(settings, as_of=NOW)
    assert data["signal"]["state"] == "available"
    assert data["signal"]["evidence"][0]["quote"] == BODY
    assert data["signal"]["direction"] == "up"
    assert data["signal"]["model"] == "fixture-model"
    signal_row(settings, doc_id, offset=-2, quote="fabricated quote")
    assert snapshot(settings, as_of=NOW)["signal"]["state"] == "unverified"


def test_web_anonymous_evidence_and_signal_expiry(settings):
    doc_id = seeded(settings)
    signal_row(settings, doc_id, quote=anonymize(BODY), anonymous=True)
    assert snapshot(settings, as_of=NOW)["signal"]["anonymous"]
    assert snapshot(settings, as_of=NOW - timedelta(seconds=20))["signal"]["state"] != "available"
    # The same fixed cutoff is validated without making a future-dated request.
    db = engine(settings)
    try:
        with transaction(db) as session:
            for row in session.query(Signal):
                row.as_of = NOW.timestamp() - 6 * 86400
    finally:
        db.dispose()
    assert snapshot(settings, as_of=NOW)["signal"]["state"] == "expired"


def test_web_rejects_future_evidence_and_abstentions_are_explicit(settings):
    doc_id = seeded(settings)
    signal_row(settings, doc_id, offset=-200)
    assert snapshot(settings, as_of=NOW)["signal"]["state"] == "unverified"
    signal_row(settings, doc_id, offset=-1, quote="", direction=0, confidence=0)
    assert snapshot(settings, as_of=NOW)["signal"]["state"] == "insufficient_evidence"


def test_web_citations_use_the_original_indexed_excerpts(settings):
    # PDF extraction retains line breaks; the actual model context normalizes them.
    body = "Soybean\nstocks    Brazil\nexport supply"
    doc_id = add_document(settings, text=body, seen=NOW.timestamp() - 100)
    index_new(settings=settings)
    quote = "Soybean stocks Brazil export supply"
    assert quote not in body
    signal_row(settings, doc_id, quote=quote)
    assert snapshot(settings, as_of=NOW)["signal"]["state"] == "available"


def test_web_validation_missing_db_and_safe_cli_errors(settings, monkeypatch, capsys, tmp_path):
    for kwargs in [
        {"theme": "bad"},
        {"query": "x" * 401},
        {"k": 0},
        {"as_of": datetime.now(UTC) + timedelta(days=1)},
        {"as_of": datetime(2025, 1, 1)},
    ]:
        with pytest.raises(ValueError):
            snapshot(settings, **kwargs)
    missing = settings.model_copy(
        update={
            "database_url": settings.database_url.__class__(
                "sqlite:///" + str(tmp_path / "absent.db")
            )
        }
    )
    with pytest.raises(RuntimeError):
        snapshot(missing)
    assert not (tmp_path / "absent.db").exists()
    monkeypatch.setenv("SOJA_DATABASE_URL", settings.database_url.get_secret_value())
    monkeypatch.setattr("sys.argv", ["web", "--theme", "bad"])
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["error"] == "invalid_research_request"
    db = engine(settings)
    try:
        with transaction(db) as session:
            session.execute(text("UPDATE alembic_version SET version_num='0001'"))
    finally:
        db.dispose()
    monkeypatch.setattr("sys.argv", ["web"])
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["error"] == "research_not_ready"
