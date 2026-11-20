from datetime import UTC, datetime
from pathlib import Path

import pytest

from sojarag.config import Settings
from sojarag.db import Document, engine, new_run, transaction
from sojarag.migrate import upgrade


@pytest.fixture
def settings(tmp_path):
    result = Settings(
        data_dir=tmp_path,
        database_url="sqlite:///" + str(tmp_path / "test.db"),
        domain_interval=0,
        backoff=0,
        feeds_file=tmp_path / "feeds.yaml",
    )
    upgrade(result)
    return result


def add_document(settings, text="soybean drought rainfall", seen=None, **overrides):
    seen = seen or datetime(2026, 1, 2, tzinfo=UTC).timestamp()
    db = engine(settings)
    try:
        with transaction(db) as session:
            run = new_run(session, "fixture", settings)
            doc = Document(
                url="https://news.test/" + str(seen),
                title="Soybeans",
                source="fixture",
                first_seen_at=seen,
                available_ts=seen,
                date_origin="fixture",
                date_confidence=1,
                content_hash=str(seen) + text,
                raw_hash="fixture",
                raw_path=str(Path(settings.data_dir) / "fixture"),
                text=text,
                run_id=run.id,
            )
            for key, value in overrides.items():
                setattr(doc, key, value)
            session.add(doc)
            session.flush()
            return doc.id
    finally:
        db.dispose()


@pytest.fixture(autouse=True)
def restore_logging():
    import logging

    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers = handlers
    root.setLevel(level)
