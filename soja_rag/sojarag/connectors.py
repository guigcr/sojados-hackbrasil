"""Bounded, timestamped source discovery through the robots-aware HTTP client."""

import csv
import io
import json
import os
import re
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import feedparser
from lxml import etree, html
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .http import Fetcher


class SourceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    kind: Literal[
        "rss",
        "sitemap",
        "links",
        "gdelt_doc",
        "gdelt_gkg",
        "wayback",
        "ccnews",
        "wasde",
        "usda_archive",
        "cftc",
        "ibge",
        "nass",
        "export_sales",
    ]
    url: str = ""
    pattern: str = r"\.pdf(?:$|[?#])"
    reliability: float = Field(default=0.5, ge=0, le=1)
    limit: int = Field(default=50, ge=1, le=10000)
    max_pages: int = Field(default=20, ge=1, le=1000)
    query: str = "soybean"
    local_path: Path | None = None
    params: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def no_embedded_secrets(self) -> "SourceSpec":
        forbidden = {
            "key",
            "api_key",
            "apikey",
            "token",
            "access_token",
            "password",
            "authorization",
        }
        names = set(self.params) | {name for name, _ in parse_qsl(urlsplit(self.url).query)}
        if any(name.lower() in forbidden for name in names) or urlsplit(self.url).username:
            raise ValueError(
                "Supply credentials through environment variables, never source configuration"
            )
        return self


@dataclass
class Candidate:
    url: str
    title: str
    published: str | None = None
    raw: bytes | None = None
    media_type: str = "text/html"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DiscoveryArtifact:
    url: str
    content: bytes
    media_type: str
    observed_at: datetime


class Connector:
    def __init__(
        self,
        spec: SourceSpec,
        fetcher: Fetcher,
        on_artifact: Callable[[DiscoveryArtifact], None] | None = None,
    ):
        self.spec = spec
        self.fetcher = fetcher
        self.artifacts: list[DiscoveryArtifact] = []
        self.on_artifact = on_artifact

    def record(self, artifact: DiscoveryArtifact) -> None:
        if self.on_artifact:
            self.on_artifact(artifact)
        else:
            self.artifacts.append(artifact)

    def fetch(self, url: str, public_url: str | None = None) -> bytes:
        response = self.fetcher.get(url)
        self.record(
            DiscoveryArtifact(
                public_url or url,
                response.content,
                response.headers.get("content-type", "application/octet-stream"),
                datetime.now(UTC),
            )
        )
        return response.content

    def discover(self, start: date, end: date) -> Iterator[Candidate]:
        if end < start or end > datetime.now(UTC).date():
            raise ValueError("Require a completed discovery date interval")
        method = getattr(self, "_" + self.spec.kind)
        yield from method(start, end)

    def _rss(self, start: date, end: date) -> Iterator[Candidate]:
        for entry in feedparser.parse(self.fetch(self.spec.url)).entries[: self.spec.limit]:
            if not entry.get("link"):
                continue
            parsed = entry.get("published_parsed")
            published = (
                datetime(
                    int(parsed[0]),
                    int(parsed[1]),
                    int(parsed[2]),
                    int(parsed[3]),
                    int(parsed[4]),
                    int(parsed[5]),
                    tzinfo=UTC,
                ).isoformat()
                if parsed
                else None
            )
            yield Candidate(entry.link, entry.get("title", entry.link), published)

    def _sitemap(self, start: date, end: date) -> Iterator[Candidate]:
        queue, count = [self.spec.url], 0
        visited: set[str] = set()
        while queue and len(visited) < self.spec.max_pages and count < self.spec.limit:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            parser = etree.XMLParser(resolve_entities=False, no_network=True)
            tree = etree.fromstring(self.fetch(url), parser)
            if etree.QName(tree).localname == "sitemapindex":
                queue.extend(tree.xpath("//*[local-name()='loc']/text()"))
            else:
                for location in tree.xpath("//*[local-name()='loc']/text()"):
                    if count >= self.spec.limit:
                        break
                    yield Candidate(location, location)
                    count += 1

    def _links(self, start: date, end: date) -> Iterator[Candidate]:
        queue, emitted = [(self.spec.url, 0)], 0
        visited: set[str] = set()
        base = self.spec.url
        while queue and len(visited) < self.spec.max_pages and emitted < self.spec.limit:
            url, depth = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            tree = html.fromstring(self.fetch(url))
            for anchor in tree.xpath("//a[@href]"):
                target = urljoin(url, anchor.get("href"))
                if re.search(self.spec.pattern, target, re.I):
                    yield Candidate(target, anchor.text_content().strip() or target)
                    emitted += 1
                    if emitted >= self.spec.limit:
                        break
                elif depth < 2 and target.startswith(base) and target not in visited:
                    queue.append((target, depth + 1))

    def _gdelt_doc(self, start: date, end: date) -> Iterator[Candidate]:
        if start < datetime.now(UTC).date() - timedelta(days=90):
            raise ValueError("GDELT DOC is a rolling-window API; use GKG archives for old periods")
        url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode(
            {
                "query": self.spec.query,
                "mode": "artlist",
                "format": "json",
                "maxrecords": min(250, self.spec.limit),
                "startdatetime": start.strftime("%Y%m%d") + "000000",
                "enddatetime": end.strftime("%Y%m%d") + "235959",
            }
        )
        payload = json.loads(self.fetch(url))
        if not isinstance(payload, dict) or not isinstance(payload.get("articles"), list):
            raise ValueError("GDELT response does not contain an article list")
        for record in payload.get("articles", [])[: self.spec.limit]:
            yield Candidate(
                record["url"],
                record.get("title", record["url"]),
                metadata={"gdelt_seen": record.get("seendate"), "scope": "bounded_doc_results"},
            )

    def _gdelt_gkg(self, start: date, end: date) -> Iterator[Candidate]:
        if not self.spec.url:
            raise ValueError("GKG requires an explicit archive URL from the GDELT file list")
        raw = self.fetch(self.spec.url)
        count = 0
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for item in archive.infolist():
                if item.file_size > self.fetcher.settings.max_bytes * 20:
                    raise ValueError("GKG expanded file exceeds budget")
                with archive.open(item) as handle:
                    for row in csv.reader(
                        io.TextIOWrapper(handle, encoding="utf-8", errors="replace"), delimiter="\t"
                    ):
                        if len(row) < 5 or not re.search(self.spec.query, " ".join(row), re.I):
                            continue
                        if not row[4].startswith(("http://", "https://")):
                            continue
                        try:
                            seen = datetime.strptime(row[1][:8], "%Y%m%d").date()
                        except ValueError:
                            continue
                        if not start <= seen <= end:
                            continue
                        yield Candidate(
                            row[4],
                            row[4],
                            metadata={
                                "gdelt_seen": row[1],
                                "archive": self.spec.url,
                                "scope": "bounded_gkg_archive",
                            },
                        )
                        count += 1
                        if count >= self.spec.limit:
                            return

    def _wayback(self, start: date, end: date) -> Iterator[Candidate]:
        url = "https://web.archive.org/cdx/search/cdx?" + urlencode(
            {
                "url": self.spec.url,
                "output": "json",
                "filter": "statuscode:200",
                "from": start.strftime("%Y%m%d"),
                "to": end.strftime("%Y%m%d"),
                "collapse": "digest",
                "limit": self.spec.limit,
            }
        )
        rows = json.loads(self.fetch(url))
        if not rows:
            return
        for values in rows[1:]:
            row = dict(zip(rows[0], values, strict=True))
            target = "https://web.archive.org/web/" + row["timestamp"] + "id_/" + row["original"]
            yield Candidate(
                target,
                row["original"],
                metadata={
                    "archive_capture": row["timestamp"],
                    "original_url": row["original"],
                    "digest": row.get("digest"),
                },
            )

    def _ccnews(self, start: date, end: date) -> Iterator[Candidate]:
        from warcio.archiveiterator import ArchiveIterator

        if not self.spec.local_path:
            raise ValueError("CC-NEWS requires a downloaded WARC path")
        count = 0
        with self.spec.local_path.open("rb") as stream:
            for record in ArchiveIterator(stream):
                if record.rec_type != "response":
                    continue
                raw = record.content_stream().read(self.fetcher.settings.max_bytes + 1)
                if len(raw) > self.fetcher.settings.max_bytes:
                    continue
                if not re.search(self.spec.query, raw.decode("utf-8", errors="replace"), re.I):
                    continue
                target = record.rec_headers.get_header("WARC-Target-URI")
                captured = record.rec_headers.get_header("WARC-Date")
                if captured and not start.isoformat() <= captured[:10] <= end.isoformat():
                    continue
                yield Candidate(
                    target,
                    target,
                    raw=raw,
                    metadata={"archive_capture": captured, "warc": str(self.spec.local_path)},
                )
                count += 1
                if count >= self.spec.limit:
                    return

    def _wasde(self, start: date, end: date) -> Iterator[Candidate]:
        yield from self._usda_archive(start, end)

    def _usda_archive(self, start: date, end: date) -> Iterator[Candidate]:
        base = self.spec.url or (
            "https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates"
        )
        url = base
        emitted: set[str] = set()
        visited: set[str] = set()
        for _ in range(self.spec.max_pages):
            if url in visited:
                break
            visited.add(url)
            tree = html.fromstring(self.fetch(url))
            dates = []
            for anchor in tree.xpath("//a[@href]"):
                label = " ".join(anchor.text_content().split())
                match = re.fullmatch(r"([A-Z][a-z]{2} \d{1,2} \d{4}) - pdf", label)
                if not match:
                    continue
                released = datetime.strptime(match[1], "%b %d %Y").date()
                dates.append(released)
                target = urljoin(base, anchor.get("href"))
                if target in emitted or not start <= released <= end:
                    continue
                emitted.add(target)
                yield Candidate(
                    target,
                    f"{self.spec.name} {released.isoformat()}",
                    published=released.isoformat(),
                    metadata={
                        "reference_month": released.strftime("%Y-%m"),
                        "publication_catalog": url,
                        "publication_precision": "day; release hour unverified",
                    },
                )
                if len(emitted) >= self.spec.limit:
                    return
            if dates and min(dates) < start:
                return
            following = [
                urljoin(base, a.get("href"))
                for a in tree.xpath("//a[@href]")
                if a.text_content().strip() == "Next"
            ]
            if not following:
                return
            url = following[0]
        raise ValueError("USDA archive pagination budget exhausted before the requested start")

    def _cftc(self, start: date, end: date) -> Iterator[Candidate]:
        for year in range(start.year, end.year + 1):
            url = f"https://www.cftc.gov/files/dea/history/fut_disagg_txt_{year}.zip"
            raw = self.fetch(url)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for item in archive.infolist():
                    if item.file_size > self.fetcher.settings.max_bytes * 20:
                        raise ValueError("CFTC expanded file exceeds budget")
                    with archive.open(item) as stream:
                        reader = csv.DictReader(
                            io.TextIOWrapper(stream, encoding="utf-8-sig", errors="replace")
                        )
                        for i, row in enumerate(reader):
                            if not re.search(self.spec.query, str(row), re.I):
                                continue
                            report_date = row.get("Report_Date_as_YYYY-MM-DD", "")
                            if (
                                report_date
                                and not start.isoformat() <= report_date[:10] <= end.isoformat()
                            ):
                                continue
                            yield Candidate(
                                url + "#" + str(i),
                                "CFTC " + report_date,
                                raw=json.dumps(row).encode(),
                                media_type="application/json",
                                metadata={
                                    "report_date": report_date,
                                    "release_timestamp": "unverified",
                                },
                            )

    def _ibge(self, start: date, end: date) -> Iterator[Candidate]:
        if urlsplit(self.spec.url).scheme != "https" or urlsplit(self.spec.url).hostname not in {
            "api.ibge.gov.br",
            "servicodados.ibge.gov.br",
            "apisidra.ibge.gov.br",
        }:
            raise ValueError("IBGE source requires an official aggregate API URL")
        raw = self.fetch(self.spec.url)
        yield Candidate(
            self.spec.url,
            self.spec.name,
            raw=raw,
            media_type="application/json",
            metadata={
                "vintage_policy": "first_seen; revised series may lack original publication vintages"
            },
        )

    def _nass(self, start: date, end: date) -> Iterator[Candidate]:
        key = os.environ.get("USDA_NASS_API_KEY")
        if not key:
            raise ValueError("USDA_NASS_API_KEY is required")
        public = {
            "commodity_desc": "SOYBEANS",
            "year__GE": str(start.year),
            "year__LE": str(end.year),
            "format": "JSON",
            **self.spec.params,
        }
        base = "https://quickstats.nass.usda.gov/api/api_GET/"
        url = base + "?" + urlencode({**public, "key": key})
        raw = self.fetch(url, public_url=base + "?" + urlencode(public))
        payload = json.loads(raw)
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError(
                "NASS response does not contain data; inspect the private raw artifact"
            )
        yield Candidate(
            base + "?" + urlencode(public),
            "USDA NASS Soybeans",
            raw=raw,
            media_type="application/json",
            metadata={"release_timestamp": "unverified"},
        )

    def _export_sales(self, start: date, end: date) -> Iterator[Candidate]:
        key = os.environ.get("USDA_FAS_API_KEY")
        if not key:
            raise ValueError("USDA_FAS_API_KEY is required")
        for year in range(start.year, end.year + 1):
            url = f"https://apps.fas.usda.gov/OpenData/api/esr/exports/commodityCode/801/allCountries/marketYear/{year}"
            response = self.fetcher.get(url, headers={"API_KEY": key})
            self.record(
                DiscoveryArtifact(url, response.content, "application/json", datetime.now(UTC))
            )
            if not isinstance(json.loads(response.content), list):
                raise ValueError("Export Sales response is not a record list")
            yield Candidate(
                url,
                f"USDA Export Sales soybean {year}",
                raw=response.content,
                media_type="application/json",
                metadata={"market_year": year, "release_timestamp": "unverified"},
            )
