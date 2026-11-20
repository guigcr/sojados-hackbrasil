from functools import lru_cache
from typing import Any

import numpy as np
from sqlalchemy import select

from .config import Settings
from .db import Chunk, Document, engine, manifest_hash, transaction


def chunk(text: str, size: int = 220, overlap: int = 40) -> list[str]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("Require size > overlap >= 0")
    words = text.split()
    return [" ".join(words[i : i + size]) for i in range(0, len(words), size - overlap)]


def index_version(settings: Settings) -> str:
    return manifest_hash(
        {
            "model": settings.embed_model,
            "revision": settings.embed_revision,
            "backend": settings.embed_backend,
            "size": settings.chunk_size,
            "overlap": settings.chunk_overlap,
        }
    )


def get_model(settings: Settings) -> Any:
    return _load_encoder(settings.embed_model, settings.embed_revision)


@lru_cache(maxsize=2)
def _load_encoder(name: str, revision: str | None) -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(name, revision=revision)


def encode(model: Any, texts: list[str], settings: Settings, kind: str) -> list[list[float]]:
    prefix = kind + ": " if "e5" in settings.embed_model.lower() else ""
    result = np.asarray(model.encode([prefix + t for t in texts], normalize_embeddings=True))
    if result.ndim != 2 or result.shape[0] != len(texts) or not np.isfinite(result).all():
        raise ValueError("Invalid embedding output")
    return result.tolist()  # type: ignore[no-any-return]


def index_new(batch_docs: int = 32, settings: Settings | None = None, model: Any = None) -> int:
    settings = settings or Settings()
    if batch_docs < 1:
        raise ValueError("batch_docs must be positive")
    db = engine(settings)
    version = index_version(settings)
    encoder = model
    count = 0
    try:
        with transaction(db) as session:
            documents = session.scalars(select(Document).order_by(Document.id)).all()
            for doc in documents:
                if session.scalar(
                    select(Chunk.id)
                    .where(Chunk.doc_id == doc.id, Chunk.index_version == version)
                    .limit(1)
                ):
                    continue
                texts = [
                    doc.title + "\n" + text
                    for text in chunk(doc.text, settings.chunk_size, settings.chunk_overlap)
                ]
                vectors: list[Any] = [None] * len(texts)
                if settings.embed_backend == "dense" and texts:
                    encoder = encoder if encoder is not None else get_model(settings)
                    vectors = []
                    for start in range(0, len(texts), batch_docs):
                        vectors.extend(
                            encode(encoder, texts[start : start + batch_docs], settings, "passage")
                        )
                for position, (text, vector) in enumerate(zip(texts, vectors, strict=True)):
                    session.add(
                        Chunk(
                            id=manifest_hash([doc.id, position, version]),
                            doc_id=doc.id,
                            position=position,
                            text=text,
                            index_version=version,
                            embedding=vector,
                        )
                    )
                    count += 1
        return count
    finally:
        db.dispose()
