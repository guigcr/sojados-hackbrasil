"""Deterministic parsing and enrichment; no network access."""

import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import trafilatura
from langdetect import DetectorFactory, LangDetectException, detect_langs
from lxml import etree, html
from pypdf import PdfReader
from pypdf.errors import PdfReadError

DetectorFactory.seed = 42
PARSER_VERSION = "enrichment-2"


@dataclass(frozen=True)
class Publication:
    value: datetime | None
    origin: str
    confidence: float
    precision: str
    updated_at: str | None = None


def parse_date(value: str, origin: str, confidence: float) -> Publication | None:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except (ValueError, TypeError):
        return None
    precision = "day" if len(value.strip()) <= 10 else "timestamp"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
        origin += "_assumed_utc"
        confidence = min(confidence, 0.4)
    return Publication(parsed.astimezone(UTC), origin, confidence, precision)


def publication_date(content: str, url: str, rss_date: str | None = None) -> Publication:
    tree = html.fromstring(content or "<html/>")
    modified = tree.xpath("//meta[@property='article:modified_time']/@content")
    for script in tree.xpath("//script[@type='application/ld+json']/text()"):
        try:
            payload = json.loads(script)
        except (json.JSONDecodeError, TypeError):
            continue
        queue = payload if isinstance(payload, list) else [payload]
        while queue:
            item = queue.pop()
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph", [])
            if isinstance(graph, list):
                queue.extend(graph)
            value = item.get("datePublished")
            if isinstance(value, str):
                result = parse_date(value, "jsonld_datePublished", 0.95)
                if result:
                    return Publication(
                        result.value,
                        result.origin,
                        result.confidence,
                        result.precision,
                        str(item.get("dateModified") or "") or None,
                    )
    for name in ("article:published_time", "og:published_time", "datePublished"):
        for value in tree.xpath("//meta[@property=$name or @name=$name]/@content", name=name):
            result = parse_date(value, "html_" + name, 0.9)
            if result:
                return result
    match = re.search(r"/((?:19|20)\d{2})[/-](\d{2})[/-](\d{2})(?:/|$)", url)
    if match:
        result = parse_date("-".join(match.groups()), "url_date", 0.3)
        if result:
            return result
    if rss_date:
        result = parse_date(rss_date, "rss_published", 0.7)
        if result:
            return result
    return Publication(None, "first_seen_fallback", 0, "unknown", modified[0] if modified else None)


def parse_bytes(raw: bytes, media_type: str) -> tuple[str, str]:
    if raw.startswith(b"%PDF") or "pdf" in media_type:
        try:
            reader = PdfReader(io.BytesIO(raw))
            if len(reader.pages) > 1000:
                raise ValueError("PDF exceeds page budget")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except PdfReadError as exc:
            raise ValueError("PDF parsing failed; preserve raw artifact for inspection") from exc
        return text, "application/pdf"
    decoded = raw.decode("utf-8", errors="replace")
    if "json" in media_type:
        return json.dumps(
            json.loads(decoded), ensure_ascii=False, sort_keys=True
        ), "application/json"
    if media_type.startswith("text/plain") or "csv" in media_type:
        return decoded, media_type
    extracted = trafilatura.extract(decoded, include_comments=False, favor_precision=True)
    text = extracted or ""
    if not text:
        try:
            text = " ".join(html.fromstring(decoded or "<html/>").itertext())
        except (etree.ParserError, etree.XMLSyntaxError) as exc:
            raise ValueError("HTML parsing failed; preserve raw artifact for inspection") from exc
    return text, "text/html"


def detect_language(text: str) -> tuple[str, float]:
    try:
        result = detect_langs(text[:10000])[0]
        return (result.lang if result.lang in {"pt", "en", "es"} else "other", result.prob)
    except LangDetectException:
        return "unknown", 0.0


ENTITIES = {
    "country": {
        "BR": ["Brasil", "Brazil"],
        "US": ["United States", "Estados Unidos", "EEUU", "USA"],
        "AR": ["Argentina"],
        "CN": ["China"],
    },
    "region": {
        "BR-MT": ["Mato Grosso"],
        "BR-PR": ["Paraná", "Parana"],
        "BR-RS": ["Rio Grande do Sul"],
        "BR-GO": ["Goiás", "Goias"],
        "BR-MS": ["Mato Grosso do Sul"],
        "US-MIDWEST": ["Midwest", "Corn Belt"],
        "AR-PAMPA": ["Pampas", "Pampa"],
    },
    "port": {"PARANAGUA": ["Paranaguá", "Paranagua"], "SANTOS": ["Santos"], "ROSARIO": ["Rosario"]},
    "agency": {
        "USDA": ["USDA"],
        "CONAB": ["Conab"],
        "IBGE": ["IBGE"],
        "CFTC": ["CFTC"],
        "NOAA": ["NOAA"],
    },
    "commodity": {
        "ZS": ["soybeans", "soybean", "soja"],
        "ZM": ["soybean meal", "farelo de soja"],
        "ZL": ["soybean oil", "óleo de soja", "aceite de soja"],
    },
}


def entities(text: str) -> list[tuple[str, str]]:
    candidates = [
        (match.end() - match.start(), match.start(), match.end(), kind, name)
        for kind, vocabulary in ENTITIES.items()
        for name, aliases in vocabulary.items()
        for alias in aliases
        for match in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text, re.I)
    ]
    occupied: dict[str, list[tuple[int, int]]] = {}
    found: set[tuple[str, str]] = set()
    for _, start, end, kind, name in sorted(candidates, reverse=True):
        if any(
            start < previous_end and end > previous_start
            for previous_start, previous_end in occupied.get(kind, [])
        ):
            continue
        occupied.setdefault(kind, []).append((start, end))
        found.add((kind, name))
    return sorted(found)


def quantities(text: str) -> list[dict[str, Any]]:
    """Only unambiguous units and decimal separators; ambiguous numbers remain unconverted."""
    pattern = r"(?<![\w.,])(\d+(?:\.\d+)?)\s*(million|milhões|millones|billion|bilhões)?\s*(bushels?|sacas?|tonnes?|toneladas?|bu/ha|t/ha)\b"
    result = []
    for match in re.finditer(pattern, text, re.I):
        number, scale, unit = match.groups()
        value = float(number) * {
            "million": 1e6,
            "milhões": 1e6,
            "millones": 1e6,
            "billion": 1e9,
            "bilhões": 1e9,
        }.get((scale or "").lower(), 1)
        unit = unit.lower()
        context = text[max(0, match.start() - 100) : match.end() + 100]
        soy_context = bool(re.search(r"soybeans?|soja", context, re.I)) and not re.search(
            r"wheat|corn|barley|milho|trigo|rice|farelo|soybean meal|soybean oil", context, re.I
        )
        if unit in {"bu/ha", "t/ha"}:
            normalized = value * (27.2155422 if unit == "bu/ha" else 1000)
            dimension = "kg/ha"
        else:
            factor = (
                27.2155422 if unit.startswith("bushel") else 60 if unit.startswith("saca") else 1000
            )
            normalized, dimension = value * factor, "kg"
        result.append(
            {
                "excerpt": match.group(),
                "value": value,
                "unit": unit,
                "normalized": normalized
                if unit.startswith(("tonne", "tonelada")) or unit == "t/ha" or soy_context
                else None,
                "dimension": dimension,
                "commodity_assumption": "soybeans" if soy_context else "unresolved",
            }
        )
    return result


def shingles(text: str) -> set[str]:
    words = re.findall(r"\w+", text.casefold())
    size = min(5, len(words))
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)} if size else set()


def signature(values: set[str]) -> list[int]:
    return [
        min(
            (
                int.from_bytes(
                    hashlib.blake2b((str(seed) + value).encode(), digest_size=8).digest(), "big"
                )
                for value in values
            ),
            default=0,
        )
        for seed in range(64)
    ]


def bands(values: list[int]) -> list[str]:
    return [
        hashlib.sha256(json.dumps(values[i : i + 4]).encode()).hexdigest() for i in range(0, 64, 4)
    ]
