import hashlib
import logging
import re
from datetime import UTC, datetime
from typing import Any

import feedparser
import trafilatura
import yaml
from sqlalchemy import select

from .archive import store_raw
from .config import KEYWORDS, Settings
from .db import Document, Run, engine, new_run, transaction
from .http import Fetcher, FetchError
from .temporal import available_at, epoch

log = logging.getLogger(__name__)


def publication(entry: Any) -> tuple[datetime | None, str, float]:
    value = entry.get("published_parsed")
    if value:
        try:
            year, month, day, hour, minute, second = [int(part) for part in value[:6]]
            return (
                datetime(year, month, day, hour, minute, second, tzinfo=UTC),
                "rss_published",
                0.7,
            )
        except (ValueError, TypeError):
            pass
    return None, "first_seen_fallback", 0.0


def strip_tags(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()


def collect(settings: Settings | None = None, fetcher: Fetcher | None = None) -> dict[str, int]:
    settings = settings or Settings()
    config = yaml.safe_load(settings.feeds_file.read_text())
    feeds = config["feeds"]
    db = engine(settings)
    http = fetcher or Fetcher(settings)
    stats = {"seen": 0, "new": 0, "dup": 0, "filtered": 0, "errors": 0}
    with transaction(db) as session:
        run_id = new_run(session, "collect", settings).id
    try:
        for feed in feeds:
            try:
                response = http.get(feed["url"])
                store_raw(settings.data_dir / "raw", response.content)
                parsed = feedparser.parse(response.content)
                if parsed.bozo and not parsed.entries:
                    raise FetchError("Malformed or empty RSS")
            except FetchError as exc:
                log.error(
                    "feed_failed", extra={"source": feed["name"], "error_type": type(exc).__name__}
                )
                stats["errors"] += 1
                continue
            for entry in parsed.entries[: settings.max_documents_per_feed]:
                stats["seen"] += 1
                url = entry.get("link")
                if not url:
                    stats["filtered"] += 1
                    continue
                title = strip_tags(entry.get("title", ""))
                try:
                    article = http.get(url)
                    observed = datetime.now(UTC)
                    raw = article.content
                    text = trafilatura.extract(
                        article.text, include_comments=False, favor_precision=True
                    )
                    if not text:
                        text = strip_tags(entry.get("summary", ""))
                    if (
                        not text
                        or len(text) < 80
                        or (feed.get("filter", True) and not KEYWORDS.search(title + " " + text))
                    ):
                        stats["filtered"] += 1
                        continue
                    raw_hash, raw_path = store_raw(settings.data_dir / "raw", raw)
                    content_hash = hashlib.sha256((title + "\n" + text).encode()).hexdigest()
                    pub, origin, confidence = publication(entry)
                    with transaction(db) as session:
                        existing = session.scalar(
                            select(Document).where(
                                Document.url == url, Document.content_hash == content_hash
                            )
                        )
                        if existing:
                            stats["dup"] += 1
                            continue
                        session.add(
                            Document(
                                url=url,
                                title=title,
                                source=feed["name"],
                                lang=feed.get("lang", "unknown"),
                                published_at=epoch(pub) if pub else None,
                                first_seen_at=epoch(observed),
                                available_ts=available_at(pub, observed),
                                date_origin=origin,
                                date_confidence=confidence,
                                content_hash=content_hash,
                                raw_hash=raw_hash,
                                raw_path=raw_path,
                                text=text,
                                run_id=run_id,
                            )
                        )
                    stats["new"] += 1
                except FetchError as exc:
                    stats["errors"] += 1
                    log.error(
                        "article_failed",
                        extra={"source": feed["name"], "error_type": type(exc).__name__},
                    )
        with transaction(db) as session:
            run = session.get(Run, run_id)
            if run:
                run.status = "completed" if not stats["errors"] else "partial"
                run.manifest = {**run.manifest, **stats}
    except Exception:
        with transaction(db) as session:
            run = session.get(Run, run_id)
            if run:
                run.status = "failed"
                run.manifest = {**run.manifest, **stats}
        raise
    finally:
        if fetcher is None:
            http.close()
        db.dispose()
    return stats
