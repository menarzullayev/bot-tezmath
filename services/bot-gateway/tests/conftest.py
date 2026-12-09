import asyncio
import os
import sys

# Make src/ importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))
sys.path.insert(0, os.path.dirname(__file__))

import pytest_asyncio
from hypothesis import HealthCheck
from hypothesis import settings as hypothesis_settings

from support_db import create_payment_transactions, migrate, reset_schema
from tezmath_gateway.modules.rate_limit.infrastructure import limiter
from tezmath_gateway.shared.config import get_settings
from tezmath_gateway.shared.db import dispose_engine


@pytest_asyncio.fixture
async def db(tmp_path, monkeypatch):
    """A fresh schema built by the Alembic migrations on DATABASE_URL (or a SQLite temp file)."""
    url = os.environ.get("DATABASE_URL") or f"sqlite:///{tmp_path / 'gateway.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(get_settings(), "database_url", url)
    limiter._counters.clear()
    await dispose_engine()
    await reset_schema(url)
    await asyncio.to_thread(migrate, url)
    # payment owns transactions; create it as its migration would (tests only)
    await asyncio.to_thread(create_payment_transactions, url)
    yield url
    await dispose_engine()


hypothesis_settings.register_profile(
    "ci",
    max_examples=50,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
hypothesis_settings.load_profile("ci")
