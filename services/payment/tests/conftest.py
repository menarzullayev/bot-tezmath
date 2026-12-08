import os
import sys
from collections.abc import Iterator

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))

import pytest
from fastapi.testclient import TestClient

from support import reset_db


@pytest.fixture
def client() -> Iterator[TestClient]:
    """The real app on the test database, with an empty payment schema for this test."""
    from tezmath_payment.runtime.app import app
    from tezmath_payment.shared import config, db

    config.get_settings.cache_clear()
    db._engine = None
    reset_db()
    with TestClient(app) as test_client:
        yield test_client
    config.get_settings.cache_clear()
    db._engine = None
