import math
import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select

from .config import Settings
from .db import Chunk, Document, engine, transaction
from .index import encode, get_model, index_version
from .temporal import epoch


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def bm25(query: str, texts: list[str]) -> list[float]:
    terms = set(tokens(query))
    corpus = [tokens(text) for text in texts]
    average = max(1, sum(map(len, corpus)) / len(corpus)) if corpus else 1
    document_frequency = Counter(term for document in corpus for term in set(document))
    output = []
    for document in corpus:
        score = 0.0
        counts = Counter(document)
        for term in terms:
            frequency = counts[term]
            containing = document_frequency[term]
            inverse = math.log(1 + (len(corpus) - containing + 0.5) / (containing + 0.5))
            score += (
                inverse
                * frequency
                * 2.5
                / (frequency + 1.5 * (0.25 + 0.75 * len(document) / average))
            )
        output.append(score)
    return output


def retrieve(
    query: str,
    as_of: datetime,
    k: int = 12,
    days_back: int = 7,
    settings: Settings | None = None,
    model: Any = None,
) -> list[dict[str, Any]]:
    settings = settings or Settings()
    hi = epoch(as_of)
    if k < 1 or days_back < 1 or not query.strip():
        raise ValueError("Require query, k > 0 and days_back > 0")
    lo = epoch(as_of - timedelta(days=days_back))
    db = engine(settings)
    try:
        with transaction(db) as session:
            candidates = session.execute(
                select(Chunk, Document)
                .join(Document)
                .where(
                    Document.available_ts <= hi,
                    Document.available_ts >= lo,
                    Document.first_seen_at <= hi,
                    Document.temporal_verified.is_(True),
                    Chunk.index_version == index_version(settings),
                )
            ).all()
            if not candidates:
                return []
            scores = bm25(query, [row[0].text for row in candidates])
            if settings.embed_backend == "dense":
                encoder = model if model is not None else get_model(settings)
                query_vector = np.asarray(encode(encoder, [query], settings, "query")[0])
                dense = []
                for row in candidates:
                    vector = np.asarray(row[0].embedding)
                    if vector.shape != query_vector.shape:
                        raise ValueError("Embedding dimension mismatch; rebuild index")
                    denominator = float(np.linalg.norm(vector) * np.linalg.norm(query_vector))
                    dense.append(float(vector @ query_vector) / denominator if denominator else 0)
                lexical_rank = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
                dense_rank = sorted(range(len(scores)), key=lambda i: dense[i], reverse=True)
                lexical_positions = {item: position for position, item in enumerate(lexical_rank)}
                dense_positions = {item: position for position, item in enumerate(dense_rank)}
                scores = [
                    1 / (60 + lexical_positions[i] + 1) + 1 / (60 + dense_positions[i] + 1)
                    for i in range(len(scores))
                ]
            ranked = sorted(range(len(scores)), key=lambda i: (-scores[i], candidates[i][0].id))
            seen: set[str] = set()
            seen_clusters: set[str] = set()
            result = []
            for i in ranked:
                item, doc = candidates[i]
                if (
                    doc.content_hash in seen
                    or (doc.cluster_id and doc.cluster_id in seen_clusters)
                    or scores[i] <= 0
                ):
                    continue
                seen.add(doc.content_hash)
                seen_clusters.add(doc.cluster_id or doc.id)
                result.append(
                    {
                        "doc_id": doc.id,
                        "source": doc.source,
                        "title": doc.title,
                        "available_ts": doc.available_ts,
                        "text": item.text,
                        "score": scores[i],
                        "url": doc.url,
                    }
                )
                if len(result) >= k:
                    break
            return result
    finally:
        db.dispose()
