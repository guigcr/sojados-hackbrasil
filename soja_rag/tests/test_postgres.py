import os
from datetime import UTC, datetime

import numpy as np
import pytest

from sojarag.config import Settings
from sojarag.index import index_new
from sojarag.migrate import upgrade
from sojarag.retrieve import retrieve
from tests.conftest import add_document


@pytest.mark.postgres
def test_postgres_schema_and_temporal_search(tmp_path):
    url = os.environ.get("SOJA_TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set SOJA_TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    settings = Settings(data_dir=tmp_path, database_url=url)
    upgrade(settings)
    import uuid

    unique = str(uuid.uuid4())
    doc = add_document(settings, text="integration soybean port " + unique)
    settings = settings.model_copy(update={"embed_backend": "dense"})

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.array([[1.0, 0.0] for _ in texts])

    encoder = Encoder()
    index_new(settings=settings, model=encoder)
    results = retrieve(
        "integration", datetime(2026, 1, 3, tzinfo=UTC), settings=settings, model=encoder
    )
    assert any(item["doc_id"] == doc for item in results)
    assert not retrieve(
        "integration", datetime(2025, 1, 1, tzinfo=UTC), settings=settings, model=encoder
    )
