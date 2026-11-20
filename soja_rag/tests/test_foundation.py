import hashlib
import json
import logging
import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import select

from sojarag.archive import store_raw
from sojarag.cli import main
from sojarag.collect import collect, publication, strip_tags
from sojarag.config import Settings
from sojarag.db import Chunk, Document, Run, engine, manifest_hash, transaction
from sojarag.http import Fetcher, FetchError, RobotsDenied
from sojarag.index import chunk, encode, index_new
from sojarag.logging import JsonFormatter, configure_logging
from sojarag.migrate import import_legacy, upgrade
from sojarag.retrieve import bm25, retrieve
from sojarag.signals import SignalOutput, anonymize, extract, run, validate_evidence
from sojarag.temporal import available_at, epoch
from tests.conftest import add_document


def test_settings_temporal_and_archive(settings, tmp_path):
    with pytest.raises(ValueError):
        Settings(chunk_size=20, chunk_overlap=20)
    with pytest.raises(ValueError):
        Settings(database_url="mysql://host/db")
    before = datetime(2020, 1, 1, tzinfo=UTC)
    seen = datetime(2026, 1, 1, tzinfo=UTC)
    assert available_at(before, seen) == epoch(seen)
    assert available_at(None, seen) == epoch(seen)
    assert available_at(seen, before) == epoch(seen)
    with pytest.raises(ValueError):
        epoch(datetime(2020, 1, 1))
    digest, path = store_raw(tmp_path / "objects", b"news")
    assert digest == hashlib.sha256(b"news").hexdigest()
    assert store_raw(tmp_path / "objects", b"news") == (digest, path)
    from pathlib import Path

    Path(path).write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        store_raw(tmp_path / "objects", b"news")
    assert manifest_hash({"a": 1, "b": 2}) == manifest_hash({"b": 2, "a": 1})
    upgrade(settings)  # repeated schema migration
    db = engine(settings)
    with pytest.raises(RuntimeError), transaction(db) as session:
        session.add(Run(kind="rollback", config={}))
        raise RuntimeError()
    with transaction(db) as session:
        assert not session.scalars(select(Run)).all()
    db.dispose()


def test_logging(capsys):
    formatter = JsonFormatter()
    record = logging.LogRecord("test", logging.INFO, "", 0, "hello", (), None)
    record.run_id = "abc"
    assert json.loads(formatter.format(record))["run_id"] == "abc"
    configure_logging()
    logging.getLogger("test").info("test")
    assert '"event": "test"' in capsys.readouterr().err


def test_publication():
    date, origin, confidence = publication({"published_parsed": (2020, 1, 1, 0, 0, 0)})
    assert date.year == 2020 and confidence > 0 and origin == "rss_published"
    assert publication({"updated_parsed": (2020, 1, 1, 0, 0, 0)})[0] is None
    assert publication({"published_parsed": (2020, 19, 1, 0, 0, 0)})[0] is None
    assert strip_tags("<p> soy  beans </p>") == "soy beans"


def test_collection_versions_and_failures(settings, monkeypatch):
    settings.feeds_file.write_text("feeds:\n  - name: test\n    url: https://news.test/feed\n")
    rss = b"""<rss version="2.0"><channel><title>x</title>
    <item><title>soybean report</title><link>https://news.test/a</link>
    <pubDate>Wed, 01 Jan 2020 00:00:00 GMT</pubDate><description>soybean news</description></item>
    <item><title>empty</title></item>
    </channel></rss>"""
    content = [("soybean drought " * 30).encode()]

    def response(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow:")
        if request.url.path == "/feed":
            return httpx.Response(200, content=rss)
        return httpx.Response(200, content=content[0])

    client = httpx.Client(transport=httpx.MockTransport(response))
    fetcher = Fetcher(settings, client)
    monkeypatch.setattr("sojarag.collect.trafilatura.extract", lambda text, **kw: text)
    assert collect(settings, fetcher)["new"] == 1
    assert collect(settings, fetcher)["dup"] == 1
    content[0] = b"soybean rainfall " * 30
    assert collect(settings, fetcher)["new"] == 1
    db = engine(settings)
    with transaction(db) as session:
        docs = session.scalars(select(Document)).all()
        assert len(docs) == 2
        assert all(doc.available_ts >= doc.first_seen_at > doc.published_at for doc in docs)
    db.dispose()
    content[0] = b"short"
    assert collect(settings, fetcher)["filtered"] >= 1
    client.close()
    broken = Fetcher(
        settings, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    )
    assert collect(settings, broken)["errors"] == 1
    broken.client.close()


def test_http_policy_redirect_retry_and_limits(settings, monkeypatch):
    monkeypatch.setattr("sojarag.http.time.sleep", lambda delay: None)
    attempts = []

    def response(request):
        attempts.append(str(request.url))
        if request.url.host == "blocked.test":
            return httpx.Response(403)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\nCrawl-delay: 1")
        if request.url.host == "blocked.test":
            return httpx.Response(403)
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "https://blocked.test/data"})
        if request.url.path == "/retry" and attempts.count(str(request.url)) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, text="ok")

    client = httpx.Client(transport=httpx.MockTransport(response))
    fetcher = Fetcher(settings, client)
    assert fetcher.get("https://news.test/retry").text == "ok"
    with pytest.raises(RobotsDenied):
        fetcher.get("https://news.test/private")
    with pytest.raises(RobotsDenied):
        fetcher.get("https://news.test/redirect")
    with pytest.raises(FetchError):
        fetcher._request("file:///secret")
    fetcher.close()
    client.close()
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(FetchError):
        Fetcher(settings, bad)._request("https://a.test/data")
    bad.close()
    oversized = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * 2048))
    )
    with pytest.raises(FetchError):
        Fetcher(settings.model_copy(update={"max_bytes": 1024}), oversized)._request(
            "https://a.test"
        )
    oversized.close()


def test_http_transport_redirect_failure_and_retry_dates(settings, monkeypatch):
    monkeypatch.setattr("sojarag.http.time.sleep", lambda delay: None)

    def disconnected(request):
        raise httpx.ConnectError("offline")

    client = httpx.Client(transport=httpx.MockTransport(disconnected))
    with pytest.raises(FetchError):
        Fetcher(settings, client)._request("https://a.test")
    client.close()
    for headers in [
        {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"},
        {"Retry-After": "invalid"},
        {"Retry-After": "99999"},
    ]:
        client = httpx.Client(
            transport=httpx.MockTransport(
                lambda r, headers=headers: httpx.Response(429, headers=headers)
            )
        )
        with pytest.raises(FetchError):
            Fetcher(settings, client)._request("https://a.test")
        client.close()
    for headers in [{}, {"location": "/again"}]:

        def redirect(request, headers=headers):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(302, headers=headers)

        client = httpx.Client(transport=httpx.MockTransport(redirect))
        with pytest.raises(FetchError):
            Fetcher(settings, client).get("https://a.test/data")
        client.close()
    owned = Fetcher(settings)
    owned.close()


def test_chunking_index_bm25_and_temporal_access(settings):
    assert chunk("a b c", 2, 1) == ["a b", "b c", "c"]
    with pytest.raises(ValueError):
        chunk("test", 2, 2)
    doc = add_document(settings)
    assert index_new(settings=settings) > 0
    assert index_new(settings=settings) == 0
    with pytest.raises(ValueError):
        index_new(0, settings)
    as_of = datetime(2026, 1, 3, tzinfo=UTC)
    assert retrieve("soybean", as_of, settings=settings)[0]["doc_id"] == doc
    assert retrieve("soybean", datetime(2025, 1, 1, tzinfo=UTC), settings=settings) == []
    assert retrieve("unrelated", as_of, settings=settings) == []
    with pytest.raises(ValueError):
        retrieve("soybean", datetime(2025, 1, 1), settings=settings)
    with pytest.raises(ValueError):
        retrieve("", as_of, settings=settings)
    assert bm25("x", []) == []


@given(st.floats(min_value=1, max_value=1_000_000, allow_nan=False, allow_infinity=False))
def test_availability_monotonic(first_seen):
    old = datetime.fromtimestamp(first_seen, UTC)
    newer = datetime.fromtimestamp(first_seen + 100, UTC)
    assert available_at(old, newer) >= epoch(newer)


def test_future_and_unverified_documents_are_excluded(settings):
    add_document(settings, seen=datetime(2026, 1, 4, tzinfo=UTC).timestamp())
    add_document(
        settings, seen=datetime(2026, 1, 1, tzinfo=UTC).timestamp(), temporal_verified=False
    )
    index_new(settings=settings)
    assert retrieve("soybean", datetime(2026, 1, 3, tzinfo=UTC), settings=settings) == []


def test_dense_index_version_and_embedding_validation(settings):
    settings = settings.model_copy(update={"embed_backend": "dense"})
    add_document(settings)

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.array([[1.0, 0.0] for text in texts])

    model = Encoder()
    assert index_new(settings=settings, model=model) > 0
    assert retrieve("soybean", datetime(2026, 1, 3, tzinfo=UTC), settings=settings, model=model)
    with pytest.raises(ValueError):
        encode(SimpleNamespace(encode=lambda *a, **k: [float("nan")]), ["x"], settings, "query")
    db = engine(settings)
    with transaction(db) as session:
        session.scalars(select(Chunk)).first().embedding = [1.0, 2.0, 3.0]
    with pytest.raises(ValueError):
        retrieve("soybean", datetime(2026, 1, 3, tzinfo=UTC), settings=settings, model=model)
    db.dispose()


def test_signal_schema_cache_grounding_and_anonymization(settings):
    from sojarag.signals import Citation

    docs = [
        {"doc_id": "full-id", "available_ts": 1, "text": "soybean drought sharply reduced output"}
    ]
    output = SignalOutput(
        direction="down",
        confidence=0.7,
        summary="impact",
        evidence=[Citation(doc_id="full-id", quote="drought sharply reduced")],
    )
    validate_evidence(output, docs)
    with pytest.raises(ValueError):
        validate_evidence(output, [{"doc_id": "full-id", "text": "different"}])
    with pytest.raises(ValueError):
        SignalOutput(direction="up", confidence=2, summary="x", evidence=[])
    with pytest.raises(ValueError):
        validate_evidence(
            SignalOutput(direction="up", confidence=0.5, summary="x", evidence=[]), docs
        )
    with pytest.raises(ValueError):
        validate_evidence(
            SignalOutput(direction="up", confidence=0.5, summary="x", evidence=[]), []
        )
    assert "China" not in anonymize("China report on 2020-01-01")
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="tool_use", name="record_signal", input=output.model_dump())
            ],
            usage=SimpleNamespace(input_tokens=5, output_tokens=10),
        )

    provider = SimpleNamespace(messages=SimpleNamespace(create=create))
    db = engine(settings)
    with transaction(db) as session:
        first = extract(
            docs, "weather", datetime(2026, 1, 3, tzinfo=UTC), settings, provider, session
        )
        second = extract(
            docs, "weather", datetime(2026, 1, 3, tzinfo=UTC), settings, provider, session
        )
        assert first[2] and not second[2] and len(calls) == 1
        replicate = extract(
            docs,
            "weather",
            datetime(2026, 1, 3, tzinfo=UTC),
            settings,
            provider,
            session,
            replicate_id="new-experiment",
        )
        assert replicate[2] and replicate[1] != first[1] and len(calls) == 2
        assert (
            extract([], "weather", datetime(2026, 1, 3, tzinfo=UTC), settings, None, session)[
                0
            ].confidence
            == 0
        )
        with pytest.raises(ValueError):
            extract(docs, "weather", datetime(1970, 1, 1, tzinfo=UTC), settings, provider, session)
    db.dispose()


def test_signals_run_and_budget(settings):
    settings = settings.model_copy(update={"llm_cutoff": "2026-06"})
    assert (
        run(datetime(2026, 1, 2).date(), datetime(2026, 1, 2).date(), settings=settings)[
            "llm_calls"
        ]
        == 0
    )
    with pytest.raises(ValueError):
        run(datetime(2026, 1, 3).date(), datetime(2026, 1, 2).date(), settings=settings)
    with pytest.raises(ValueError):
        run(datetime(2026, 1, 2).date(), datetime(2026, 1, 2).date(), settings=Settings())


def test_cli_commands(settings, monkeypatch, capsys):
    monkeypatch.setenv("SOJA_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("SOJA_DATABASE_URL", settings.database_url.get_secret_value())
    assert main(["migrate"]) == 0
    assert main(["doctor"]) == 0
    assert main(["stats"]) == 0
    assert main(["index"]) == 0
    assert main(["search", "soybean", "--as-of", "2026-01-01T00:00:00Z"]) == 0
    assert main(["search", "soybean", "--as-of", "2026-01-01"]) == 1
    assert main(["signals", "--identified", "--start", "2020-01-01"]) == 1
    assert "error" in capsys.readouterr().out


def test_legacy_import_requires_evidence(settings, tmp_path):
    with pytest.raises(ValueError):
        import_legacy(tmp_path / "missing", engine(settings), settings)
    legacy = tmp_path / "legacy.db"
    connection = sqlite3.connect(legacy)
    connection.execute("CREATE TABLE docs (id,url,title,source,lang,captured_at,published_at,text)")
    connection.execute(
        "INSERT INTO docs VALUES (?,?,?,?,?,?,?,?)",
        (
            "a",
            "https://x.test",
            "x",
            "source",
            "en",
            "2026-01-01T00:00:00+00:00",
            "2020-01-01T00:00:00+00:00",
            "soybean drought",
        ),
    )
    connection.commit()
    connection.close()
    db = engine(settings)
    with pytest.raises(ValueError):
        import_legacy(legacy, db, settings)
    import gzip

    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    (raw / "a.html.gz").write_bytes(gzip.compress(b"<p>soybean drought</p>"))
    assert import_legacy(legacy, db, settings)["imported"] == 1
    assert import_legacy(legacy, db, settings)["existing"] == 1
    with transaction(db) as session:
        assert not session.scalars(select(Document)).first().temporal_verified
    db.dispose()


def test_actual_retrieval_property():
    from tempfile import TemporaryDirectory

    from hypothesis import settings as hypothesis_settings

    @hypothesis_settings(max_examples=20, deadline=None)
    @given(
        st.lists(st.integers(min_value=1, max_value=100), min_size=1, max_size=8, unique=True),
        st.integers(min_value=1, max_value=100),
    )
    def check(observed, cutoff):
        from pathlib import Path

        with TemporaryDirectory() as tmp:
            settings = Settings(
                data_dir=Path(tmp), database_url="sqlite:///" + tmp + "/property.db"
            )
            upgrade(settings)
            for instant in observed:
                add_document(settings, seen=instant, text="soybean observation " + str(instant))
            index_new(settings=settings)
            hits = retrieve(
                "soybean", datetime.fromtimestamp(cutoff, UTC), k=20, days_back=1, settings=settings
            )
            assert all(hit["available_ts"] <= cutoff for hit in hits)
            assert len(hits) == sum(instant <= cutoff for instant in observed)

    check()


def test_compressed_http_response_is_decoded_once(settings):
    import gzip

    raw = b"<rss>soybean market</rss>"
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, headers={"Content-Encoding": "gzip"}, content=gzip.compress(raw)
            )
        )
    )
    response = Fetcher(settings, client)._request("https://news.test")
    assert response.content == raw
    assert "content-encoding" not in response.headers
    client.close()


def test_configuration_errors_do_not_print_credentials(monkeypatch, capsys):
    monkeypatch.setenv("SOJA_DATABASE_URL", "mysql://user:do-not-print-this@localhost/db")
    assert main(["doctor"]) == 1
    output = capsys.readouterr()
    assert "do-not-print-this" not in output.out + output.err


def test_partial_signal_run_keeps_cache_but_is_not_evaluable(settings, monkeypatch):
    from sojarag.db import LLMCache, Signal
    from sojarag.model import attach_news_features
    from sojarag.signals import SignalOutput

    config = settings.model_copy(update={"llm_cutoff": "2026-06"})
    calls = []

    def extracted(docs, theme, as_of, settings, client, session, anonymous, replicate_id=None):
        if calls:
            raise ValueError("Invalid provider evidence")
        calls.append(theme)
        session.add(LLMCache(key="successful", response="{}", input_tokens=1, output_tokens=1))
        return (
            SignalOutput(direction="neutral", confidence=0, summary="abstain", evidence=[]),
            "successful",
            True,
        )

    monkeypatch.setattr("sojarag.signals.extract", extracted)
    with pytest.raises(ValueError):
        run(
            datetime(2026, 1, 2).date(),
            datetime(2026, 1, 2).date(),
            settings=config,
            client=object(),
        )
    db = engine(settings)
    with transaction(db) as session:
        record = session.scalars(select(Run).where(Run.kind == "signals")).one()
        assert record.status == "failed"
        assert session.get(LLMCache, "successful") is not None
        assert len(session.scalars(select(Signal)).all()) == 1
        failed_id = record.id
    import pandas as pd

    with pytest.raises(ValueError, match="completed"):
        attach_news_features(pd.DataFrame(), config, failed_id)
    db.dispose()
