import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .config import Settings


class Base(DeclarativeBase):
    pass


def identity() -> str:
    return str(uuid.uuid4())


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    created_at: Mapped[float] = mapped_column(default=lambda: datetime.now(UTC).timestamp())
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(default="running")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("url", "content_hash"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String)
    lang: Mapped[str] = mapped_column(String, default="unknown")
    published_at: Mapped[float | None] = mapped_column(Float)
    first_seen_at: Mapped[float] = mapped_column(Float)
    available_ts: Mapped[float] = mapped_column(Float, index=True)
    date_origin: Mapped[str] = mapped_column(String)
    date_confidence: Mapped[float] = mapped_column(Float)
    temporal_verified: Mapped[bool] = mapped_column(default=True)
    content_hash: Mapped[str] = mapped_column(String, index=True)
    raw_hash: Mapped[str] = mapped_column(String)
    raw_path: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    parser_version: Mapped[str] = mapped_column(String, default="trafilatura-v2")
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    cluster_id: Mapped[str | None] = mapped_column(String, index=True)
    processing: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")


class SourceArtifact(Base):
    __tablename__ = "source_artifacts"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    source: Mapped[str] = mapped_column(String, index=True)
    url: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[float] = mapped_column(Float)
    raw_hash: Mapped[str] = mapped_column(String)
    raw_path: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String)


class Fingerprint(Base):
    __tablename__ = "fingerprints"
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    signature: Mapped[list[int]] = mapped_column(JSON)
    shingles: Mapped[list[str]] = mapped_column(JSON)


class FingerprintBand(Base):
    __tablename__ = "fingerprint_bands"
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String, index=True)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (UniqueConstraint("doc_id", "position", "index_version"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    index_version: Mapped[str] = mapped_column(String, index=True)
    embedding: Mapped[Any | None] = mapped_column(JSON().with_variant(Vector(), "postgresql"))


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (UniqueConstraint("kind", "name"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    kind: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)


class DocumentEntity(Base):
    __tablename__ = "document_entities"
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), primary_key=True)


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (UniqueConstraint("run_id", "as_of", "theme"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    as_of: Mapped[float] = mapped_column(Float, index=True)
    theme: Mapped[str] = mapped_column(String)
    direction: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    summary: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    model: Mapped[str] = mapped_column(String)
    request_hash: Mapped[str] = mapped_column(String)


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("instrument", "event_ts", "available_ts", "run_id"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    instrument: Mapped[str] = mapped_column(String, index=True)
    event_ts: Mapped[float] = mapped_column(Float)
    available_ts: Mapped[float] = mapped_column(Float, index=True)
    close: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))


class Feature(Base):
    __tablename__ = "features"
    __table_args__ = (UniqueConstraint("name", "instrument", "as_of", "run_id"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=identity)
    name: Mapped[str] = mapped_column(String)
    instrument: Mapped[str] = mapped_column(String)
    as_of: Mapped[float] = mapped_column(Float)
    available_ts: Mapped[float] = mapped_column(Float)
    value: Mapped[float] = mapped_column(Float)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))


class LLMCache(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    response: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)


def engine(settings: Settings) -> Engine:
    url = settings.database_url.get_secret_value()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    result = create_engine(url, pool_pre_ping=True)
    if result.dialect.name == "sqlite":
        from sqlalchemy import event

        @event.listens_for(result, "connect")
        def sqlite_pragmas(connection: Any, _: Any) -> None:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")

    return result


@contextmanager
def transaction(db: Engine) -> Iterator[Session]:
    with Session(db) as session, session.begin():
        yield session


def new_run(session: Session, kind: str, settings: Settings) -> Run:
    config = settings.model_dump(mode="json", exclude={"database_url"})
    import importlib.metadata
    import platform
    from pathlib import Path

    code = {
        path.name: manifest_hash(path.read_text()) for path in Path(__file__).parent.glob("*.py")
    }
    run = Run(
        kind=kind,
        config=config,
        manifest={
            "code_sha256": manifest_hash(code),
            "python": platform.python_version(),
            "versions": {
                name: importlib.metadata.version(name)
                for name in ("sojarag", "sqlalchemy", "httpx", "pydantic")
            },
        },
    )
    session.add(run)
    session.flush()
    return run


def manifest_hash(value: Any) -> str:
    import hashlib

    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
