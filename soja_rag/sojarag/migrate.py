import gzip
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select
from sqlalchemy.engine import Engine

from .archive import store_raw
from .config import ROOT, Settings
from .db import Document, engine, new_run, transaction
from .temporal import available_at, epoch


def schema_head() -> str:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    if head is None:
        raise ValueError("No schema migration head exists")
    return head


def upgrade(settings: Settings) -> None:
    db = engine(settings)
    try:
        with db.begin() as connection:
            if db.dialect.name == "postgresql":
                connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
            config = Config(str(ROOT / "alembic.ini"))
            config.set_main_option("script_location", str(ROOT / "migrations"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        db.dispose()


def import_legacy(source: Path, db: Engine, settings: Settings) -> dict[str, int]:
    if not source.is_file():
        raise ValueError("Legacy SQLite file does not exist")
    counts = {"imported": 0, "existing": 0}
    # Read-only connection protects the original database.
    legacy = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    legacy.row_factory = sqlite3.Row
    try:
        with transaction(db) as session:
            run = new_run(session, "legacy_import", settings)
            for row in legacy.execute("SELECT * FROM docs"):
                seen = epoch(datetime.fromisoformat(row["captured_at"]))
                pub = (
                    epoch(datetime.fromisoformat(row["published_at"]))
                    if row["published_at"]
                    else None
                )
                digest = hashlib.sha256((row["title"] + "\n" + row["text"]).encode()).hexdigest()
                if session.scalar(
                    select(Document.id).where(
                        Document.url == row["url"], Document.content_hash == digest
                    )
                ):
                    counts["existing"] += 1
                    continue
                raw = source.parent / "raw" / (row["id"] + ".html.gz")
                if not raw.exists():
                    raise ValueError("Missing legacy raw HTML: " + row["id"])
                raw_hash, raw_path = store_raw(
                    settings.data_dir / "raw", gzip.decompress(raw.read_bytes())
                )
                session.add(
                    Document(
                        url=row["url"],
                        title=row["title"],
                        source=row["source"],
                        lang=row["lang"] or "unknown",
                        published_at=pub,
                        first_seen_at=seen,
                        available_ts=available_at(
                            datetime.fromisoformat(row["published_at"])
                            if row["published_at"]
                            else None,
                            datetime.fromisoformat(row["captured_at"]),
                        ),
                        date_origin="legacy_unverified",
                        date_confidence=0,
                        temporal_verified=False,
                        content_hash=digest,
                        raw_hash=raw_hash,
                        raw_path=raw_path,
                        text=row["text"],
                        parser_version="legacy",
                        run_id=run.id,
                    )
                )
                counts["imported"] += 1
            run.status = "completed"
            run.manifest = {
                **run.manifest,
                **counts,
                "legacy_source": str(source.resolve()),
                "signals_policy": "Original signals remain in the read-only source; regenerate under versioned runs.",
            }
        return counts
    finally:
        legacy.close()
