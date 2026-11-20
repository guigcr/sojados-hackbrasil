import io
import json
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from sojarag.connectors import Candidate, Connector, SourceSpec
from sojarag.db import Document, DocumentEntity, SourceArtifact, engine, new_run, transaction
from sojarag.enrich import (
    bands,
    detect_language,
    entities,
    parse_bytes,
    parse_date,
    publication_date,
    quantities,
    shingles,
    signature,
)
from sojarag.http import Fetcher
from sojarag.ingest import ingest, load_source, reprocess, save_candidate
from sojarag.quality import quality_report

START, END = date(2024, 1, 1), date(2024, 12, 31)
ARTICLE = (
    "The USDA soybean report discussed rainfall in Brazil and Argentina. "
    "Drought in Mato Grosso affected soybeans shipped through Paranaguá. "
) * 8


def client_for(settings, routes):
    def reply(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow:")
        value = routes(request)
        return value if isinstance(value, httpx.Response) else httpx.Response(200, content=value)

    return Fetcher(settings, httpx.Client(transport=httpx.MockTransport(reply)))


def zipped(text):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as out:
        out.writestr("data.csv", text)
    return result.getvalue()


def test_publication_cascade_and_language():
    raw = (
        '<script type="application/ld+json">'
        + json.dumps(
            {"@graph": [{"datePublished": "2024-02-01T12:00:00Z", "dateModified": "2024-03-01"}]}
        )
        + "</script>"
    )
    result = publication_date(raw, "https://a.test/2020/01/01/story", "2019-01-01")
    assert result.value.year == 2024 and result.updated_at == "2024-03-01"
    assert result.origin == "jsonld_datePublished"
    for name in ["article:published_time", "og:published_time", "datePublished"]:
        assert (
            publication_date(
                f'<meta name="{name}" content="2024-02-01T12:00:00Z">', "https://a.test"
            ).value.month
            == 2
        )
    assert publication_date("", "https://a.test/2024/01/02/story").confidence <= 0.4
    assert publication_date("", "https://a.test", "2024-02-01").precision == "day"
    only_updated = publication_date(
        '<meta property="article:modified_time" content="2024-03-01">', "https://a.test"
    )
    assert only_updated.value is None and only_updated.updated_at == "2024-03-01"
    assert parse_date("bad", "test", 0.5) is None
    assert (
        publication_date('<script type="application/ld+json">bad</script>', "https://a.test").value
        is None
    )
    assert (
        publication_date(
            '<script type="application/ld+json">[1,{"datePublished":"bad"}]</script>',
            "https://a.test",
        ).value
        is None
    )
    assert detect_language(ARTICLE)[0] == "en"
    assert detect_language("")[0] == "unknown"
    assert ("agency", "USDA") in entities(ARTICLE)
    assert ("region", "BR-MT") in entities(ARTICLE)
    assert ("port", "PARANAGUA") in entities(ARTICLE)
    assert ("region", "BR-MS") in entities("Mato Grosso do Sul")
    assert ("region", "BR-MT") not in entities("Mato Grosso do Sul")


def test_parsing_units_and_fingerprints():
    assert parse_bytes(json.dumps({"soy": 3}).encode(), "application/json")[0] == '{"soy": 3}'
    assert parse_bytes(b"soybean plain", "text/plain")[0] == "soybean plain"
    assert "soybean" in parse_bytes(b"<html><body>soybean</body></html>", "text/html")[0]
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    raw = io.BytesIO()
    writer.write(raw)
    assert parse_bytes(raw.getvalue(), "application/pdf")[1] == "application/pdf"
    values = quantities("Soybeans: 2 million bushels; 3 sacas; 4 tonnes; 5 bu/ha; 6 t/ha")
    assert len(values) == 5
    assert values[0]["normalized"] == pytest.approx(2e6 * 27.2155422)
    assert values[1]["normalized"] == 180
    assert values[2]["normalized"] == 4000
    assert values[3]["dimension"] == "kg/ha"
    assert quantities("Wheat: 2 million bushels")[0]["normalized"] is None
    with pytest.raises(ValueError, match="PDF parsing"):
        parse_bytes(b"%PDF invalid", "application/pdf")
    assert shingles("") == set()
    assert signature(shingles("soybean weather")) == signature(shingles("SOYBEAN weather"))
    assert len(bands(signature(set()))) == 16


def test_rss_sitemap_and_html_discovery(settings):
    rss = b'<rss version="2.0"><channel><item><title>Soy</title><link>https://a.test/story</link><pubDate>Mon, 01 Jan 2024 12:00:00 GMT</pubDate></item><item><title>Missing</title></item></channel></rss>'
    fetcher = client_for(settings, lambda request: rss)
    items = list(
        Connector(SourceSpec(name="rss", kind="rss", url="https://a.test/rss"), fetcher).discover(
            START, END
        )
    )
    assert len(items) == 1 and "2024-01-01" in items[0].published
    fetcher.client.close()

    def sitemap(request):
        if request.url.path == "/index":
            return b"<sitemapindex><sitemap><loc>https://a.test/map</loc></sitemap></sitemapindex>"
        return b"<urlset><url><loc>https://a.test/a</loc></url><url><loc>https://a.test/b</loc></url></urlset>"

    fetcher = client_for(settings, sitemap)
    result = list(
        Connector(
            SourceSpec(name="map", kind="sitemap", url="https://a.test/index", limit=1), fetcher
        ).discover(START, END)
    )
    assert len(result) == 1
    fetcher.client.close()

    def links(request):
        return b'<a href="/catalog/sub">more</a><a href="/file.pdf">report</a>'

    fetcher = client_for(settings, links)
    result = list(
        Connector(
            SourceSpec(name="links", kind="links", url="https://a.test/catalog", limit=1), fetcher
        ).discover(START, END)
    )
    assert result[0].url == "https://a.test/file.pdf"
    fetcher.client.close()


def test_gdelt_and_wayback_discovery(settings):
    now = datetime.now(UTC).date()
    payload = {
        "articles": [{"url": "https://a.test/soy", "title": "Soy", "seendate": "20260101T000000Z"}]
    }
    fetcher = client_for(settings, lambda r: json.dumps(payload).encode())
    source = SourceSpec(name="gdelt", kind="gdelt_doc")
    items = list(Connector(source, fetcher).discover(now, now))
    assert items[0].published is None and items[0].metadata["gdelt_seen"]
    with pytest.raises(ValueError, match="rolling"):
        list(Connector(source, fetcher).discover(START, END))
    fetcher.client.close()
    gkg = "id\t20230101000000\t1\tsource\thttps://a.test/old-soybean\tSOYBEAN\n"
    gkg += "id\t20240101000000\t1\tsource\thttps://a.test/soybean\tSOYBEAN\n"
    fetcher = client_for(settings, lambda r: zipped(gkg))
    items = list(
        Connector(
            SourceSpec(name="gkg", kind="gdelt_gkg", url="https://a.test/file.zip", limit=1),
            fetcher,
        ).discover(START, END)
    )
    assert len(items) == 1 and items[0].metadata["gdelt_seen"] == "20240101000000"
    with pytest.raises(ValueError):
        list(Connector(SourceSpec(name="gkg", kind="gdelt_gkg"), fetcher).discover(START, END))
    fetcher.client.close()
    cdx = [
        ["timestamp", "original", "digest"],
        ["20240101000000", "https://a.test/article", "hash"],
    ]
    fetcher = client_for(settings, lambda r: json.dumps(cdx).encode())
    items = list(
        Connector(
            SourceSpec(name="wayback", kind="wayback", url="https://a.test/*"), fetcher
        ).discover(START, END)
    )
    assert "20240101000000id_" in items[0].url
    fetcher.client.close()


def test_wasde_cftc_and_official_json(settings, monkeypatch):
    def archive(request):
        if request.url.params.get("page") == "1":
            return (
                b'<a href="/2023.pdf">Jan 10 2023 - pdf</a><a href="/old.pdf">Dec 10 2022 - pdf</a>'
            )
        return b'<a href="/2025.pdf">Dec 10 2025 - pdf</a><a href="?page=1">Next</a>'

    fetcher = client_for(settings, archive)
    spec = SourceSpec(name="wasde", kind="wasde")
    items = list(Connector(spec, fetcher).discover(date(2023, 1, 1), date(2025, 12, 31)))
    assert len(items) == 2 and items[0].url.endswith("2025.pdf")
    assert items[-1].published == "2023-01-10"
    with pytest.raises(ValueError, match="pagination budget"):
        list(Connector(spec.model_copy(update={"max_pages": 1}), fetcher).discover(START, END))
    csv = "Market_and_Exchange_Names,Report_Date_as_YYYY-MM-DD\nSOYBEANS,2024-01-02\nCORN,2024-01-02\n"
    fetcher.client.close()
    fetcher = client_for(settings, lambda r: zipped(csv))
    items = list(
        Connector(SourceSpec(name="cftc", kind="cftc", query="SOYBEAN"), fetcher).discover(
            START, END
        )
    )
    assert len(items) == 1 and items[0].media_type == "application/json"
    fetcher.client.close()
    fetcher = client_for(
        settings,
        lambda r: (
            b'{"data":[{"year":2024,"soybeans":100}]}'
            if "quickstats" in r.url.host
            else b'[{"year":2024,"soybeans":100}]'
        ),
    )
    assert list(
        Connector(
            SourceSpec(name="ibge", kind="ibge", url="https://api.ibge.gov.br/a"), fetcher
        ).discover(START, END)
    )
    with pytest.raises(ValueError):
        list(
            Connector(SourceSpec(name="ibge", kind="ibge", url="https://a.test"), fetcher).discover(
                START, END
            )
        )
    for kind, key in [("nass", "USDA_NASS_API_KEY"), ("export_sales", "USDA_FAS_API_KEY")]:
        monkeypatch.delenv(key, raising=False)
        with pytest.raises(ValueError):
            list(Connector(SourceSpec(name=kind, kind=kind), fetcher).discover(START, END))
        monkeypatch.setenv(key, "private-key-never-persist")
        connector = Connector(SourceSpec(name=kind, kind=kind), fetcher)
        items = list(connector.discover(START, END))
        assert items and "private-key" not in items[0].url
        assert all("private-key" not in record.url for record in connector.artifacts)
    fetcher.client.close()


def test_commoncrawl_local_warc(settings, tmp_path):
    from warcio.statusandheaders import StatusAndHeaders
    from warcio.warcwriter import WARCWriter

    path = tmp_path / "news.warc.gz"
    with path.open("wb") as out:
        writer = WARCWriter(out, gzip=True)
        record = writer.create_warc_record(
            "https://a.test/soy",
            "response",
            payload=io.BytesIO(ARTICLE.encode()),
            http_headers=StatusAndHeaders(
                "200 OK", [("Content-Type", "text/html")], protocol="HTTP/1.1"
            ),
            warc_headers_dict={"WARC-Date": "2024-01-01T12:00:00Z"},
        )
        writer.write_record(record)
    fetcher = client_for(settings, lambda r: b"")
    items = list(
        Connector(SourceSpec(name="cc", kind="ccnews", local_path=path, limit=1), fetcher).discover(
            START, END
        )
    )
    assert len(items) == 1 and items[0].metadata["archive_capture"] == "2024-01-01T12:00:00Z"
    with pytest.raises(ValueError):
        list(Connector(SourceSpec(name="cc", kind="ccnews"), fetcher).discover(START, END))
    with pytest.raises(ValueError):
        list(Connector(SourceSpec(name="cc", kind="ccnews"), fetcher).discover(END, START))
    fetcher.client.close()


def test_ingest_dedup_near_clusters_reprocessing_and_quality(settings, tmp_path):
    rss = b'<rss version="2.0"><channel><item><title>Soy</title><link>https://a.test/story</link></item></channel></rss>'

    def response(request):
        return rss if request.url.path == "/rss" else ARTICLE.encode()

    fetcher = client_for(settings, response)
    spec = SourceSpec(name="farm", kind="rss", url="https://a.test/rss")
    first = ingest(spec, START, END, settings, fetcher)
    assert first["new"] == 1 and first["errors"] == 0
    assert ingest(spec, START, END, settings, fetcher)["duplicate"] == 1
    db = engine(settings)
    with transaction(db) as session:
        original = session.scalars(select(Document)).one()
        doc_id = original.id
        assert original.processing["language_confidence"] > 0
        assert original.cluster_id == original.id
        assert session.scalar(select(func.count()).select_from(DocumentEntity)) > 0
        run = new_run(session, "test", settings)
        variant = Candidate(
            "https://b.test/republication", "Soy", metadata={"report_date": "2024-02-01"}
        )
        assert (
            save_candidate(
                session,
                variant,
                (ARTICLE + "extra").encode(),
                "text/plain",
                spec,
                settings,
                run.id,
                datetime.now(UTC),
            )
            == "new"
        )
    with transaction(db) as session:
        docs = session.scalars(select(Document)).all()
        assert docs[0].cluster_id == docs[1].cluster_id
        assert session.scalar(select(func.count()).select_from(SourceArtifact)) >= 2
    parsed = reprocess(doc_id, settings)
    assert Path(parsed["path"]).exists()
    assert reprocess(doc_id, settings) == parsed
    with pytest.raises(ValueError):
        reprocess("missing", settings)
    report = quality_report(settings, START, END, tmp_path / "quality.json")
    assert report["documents"] == 2 and report["cluster_duplicate_fraction"] == 0.5
    assert len(report["publication_coverage_by_month"]) == 12
    assert report["reference_period_coverage_by_source"]["farm"]["2024-02"] == 1
    assert report["publication_coverage_by_month"]["2024-02"] == 0
    assert (tmp_path / "quality.md").exists()
    with pytest.raises(ValueError):
        quality_report(settings, END, START, tmp_path / "invalid.json")
    catalog = tmp_path / "catalog.yaml"
    catalog.write_text("sources:\n - name: farm\n   kind: rss\n   url: https://a.test/rss\n")
    assert load_source(catalog, "farm").name == "farm"
    with pytest.raises(ValueError):
        load_source(catalog, "missing")
    fetcher.client.close()
    db.dispose()


def test_ingest_partial_and_truncation(settings):
    fetcher = client_for(settings, lambda r: httpx.Response(404))
    outcome = ingest(
        SourceSpec(name="bad", kind="rss", url="https://a.test/rss"), START, END, settings, fetcher
    )
    assert outcome["errors"] == 1
    fetcher.client.close()
    rss = b'<rss version="2.0"><channel><item><link>https://a.test/a</link></item></channel></rss>'
    fetcher = client_for(settings, lambda r: rss if r.url.path == "/rss" else b"short")
    outcome = ingest(
        SourceSpec(name="rss", kind="rss", url="https://a.test/rss", limit=1),
        START,
        END,
        settings,
        fetcher,
    )
    assert outcome["errors"] == 1
    fetcher.client.close()


def test_credentials_response_errors_and_archival(settings, monkeypatch):
    for kwargs in [
        {"params": {"key": "never-commit"}},
        {"url": "https://a.test?api_key=never-commit"},
        {"url": "https://user:secret@a.test"},
    ]:
        with pytest.raises(ValueError, match="environment"):
            SourceSpec(name="invalid", kind="rss", **kwargs)
    monkeypatch.setenv("USDA_NASS_API_KEY", "private-key")
    monkeypatch.setenv("USDA_FAS_API_KEY", "private-key")
    fetcher = client_for(settings, lambda r: b'{"error":"upstream rejected request"}')
    for kind in ["nass", "export_sales", "gdelt_doc"]:
        connector = Connector(SourceSpec(name=kind, kind=kind), fetcher)
        today = datetime.now(UTC).date()
        with pytest.raises(ValueError):
            list(connector.discover(today, today))
        assert len(connector.artifacts) == 1
        assert "private-key" not in connector.artifacts[0].url
    outcome = ingest(SourceSpec(name="nass", kind="nass"), START, END, settings, fetcher)
    assert outcome["errors"] == 1
    db = engine(settings)
    with transaction(db) as session:
        artifact = session.scalars(select(SourceArtifact)).one()
        assert Path(artifact.raw_path).read_bytes().startswith(b'{"error"')
        assert "private-key" not in artifact.url
    db.dispose()
    fetcher.client.close()


def test_outdated_schema_is_rejected(settings, monkeypatch, capsys):
    from sqlalchemy import text

    from sojarag.cli import main

    monkeypatch.setenv("SOJA_DATABASE_URL", settings.database_url.get_secret_value())
    db = engine(settings)
    with transaction(db) as session:
        session.execute(text("UPDATE alembic_version SET version_num = '0001'"))
    db.dispose()
    assert main(["doctor"]) == 1
    assert "outdated" in capsys.readouterr().out
    assert main(["migrate"]) == 1  # Tables already exist: never silently rewrite the revision.


def test_ingest_cli_surfaces_incomplete_run(settings, tmp_path, monkeypatch, capsys):
    from sojarag.cli import main

    monkeypatch.setenv("SOJA_DATABASE_URL", settings.database_url.get_secret_value())
    monkeypatch.setenv("SOJA_DATA_DIR", str(settings.data_dir))
    fetcher = client_for(settings, lambda r: httpx.Response(404))
    monkeypatch.setattr("sojarag.ingest.Fetcher", lambda config: fetcher)
    catalog = tmp_path / "sources.yaml"
    catalog.write_text("sources:\n - name: bad\n   kind: rss\n   url: https://a.test/rss\n")
    assert (
        main(
            [
                "ingest",
                "--catalog",
                str(catalog),
                "--source",
                "bad",
                "--start",
                "2024-01-01",
                "--end",
                "2024-12-31",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["errors"] == 1
    output = tmp_path / "report.json"
    assert (
        main(
            [
                "quality",
                "--start",
                "2024-01-01",
                "--end",
                "2024-12-31",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    assert output.with_suffix(".csv").read_text().startswith("month,")
    fetcher.client.close()
