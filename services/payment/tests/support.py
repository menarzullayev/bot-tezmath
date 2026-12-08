"""Shared test helpers: real database rows and HTTP request builders (0008.45).

The tests seed and read the database named by DATABASE_URL through SQLAlchemy, on PostgreSQL,
MySQL or SQLite (0008.43). Without DATABASE_URL, a SQLite file in the temp directory is used.
"""

import asyncio
import base64
import hashlib
import os
import tempfile
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tezmath_payment.shared.db import async_url
from tezmath_payment.shared.schema import metadata, transactions, users

os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ.setdefault("PAYME_MERCHANT_ID", "merchant-1")
os.environ.setdefault("PAYME_SECRET_KEY", "payme-secret")
os.environ.setdefault("CLICK_MERCHANT_ID", "click-merchant")
os.environ.setdefault("CLICK_SERVICE_ID", "click-service")
os.environ.setdefault("CLICK_SECRET_KEY", "click-secret")
_SQLITE_DEFAULT = os.path.join(tempfile.gettempdir(), "tezmath-payment-test.db").replace("\\", "/")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_SQLITE_DEFAULT}")

TEST_DB = os.environ["DATABASE_URL"]
# The key the app reads (CI env may inject its own value; the header must match it).
INTERNAL = {"X-Internal-Key": os.environ["INTERNAL_API_KEY"]}
ORDER_ID = "11111111-2222-3333-4444-555555555555"


def unreachable_url() -> str:
    url = make_url(TEST_DB)
    if url.get_backend_name() == "sqlite":
        return "sqlite:////nonexistent-tezmath-dir/none.db"
    return url.set(host="127.0.0.1", port=1).render_as_string(hide_password=False)


def db[T](fn: Callable[[AsyncConnection], Awaitable[T]], *, schema: bool = True) -> T:
    """Run fn in one transaction; creates the test tables first unless schema is False."""

    async def run() -> T:
        engine = create_async_engine(async_url(TEST_DB), poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                if schema:
                    await conn.run_sync(metadata.create_all)
                return await fn(conn)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _first(result: Any) -> dict[str, Any] | None:
    row = result.first()
    return None if row is None else dict(row._mapping)


async def _reset(conn: AsyncConnection) -> None:
    await conn.execute(sa.delete(transactions))
    await conn.execute(sa.delete(users))


def reset_db() -> None:
    db(_reset)


async def _add_user(
    conn: AsyncConnection, telegram_id: int, premium: bool, end: datetime | None
) -> int:
    result = await conn.execute(
        sa.insert(users).values(telegram_id=telegram_id, is_premium=premium, subscription_end=end)
    )
    return int(result.inserted_primary_key[0])


def add_user(telegram_id: int = 42, premium: bool = False, end: datetime | None = None) -> int:
    return db(lambda c: _add_user(c, telegram_id, premium, end))


async def _add_order(
    conn: AsyncConnection,
    user_id: int,
    tx_id: str,
    status: str,
    payme_id: str | None,
) -> None:
    await conn.execute(
        sa.insert(transactions).values(
            id=tx_id,
            user_id=user_id,
            amount=1000,
            method="click",
            status=status,
            period="monthly",
            payme_id=payme_id,
            created_at=datetime.now(UTC),
        )
    )


def add_order(
    user_id: int,
    tx_id: str = ORDER_ID,
    status: str = "pending",
    payme_id: str | None = None,
) -> None:
    db(lambda c: _add_order(c, user_id, tx_id, status, payme_id))


def tx_row(tx_id: str) -> dict[str, Any]:
    async def get(conn: AsyncConnection) -> dict[str, Any] | None:
        return _first(await conn.execute(sa.select(transactions).where(transactions.c.id == tx_id)))

    row = db(get)
    assert row is not None, f"no transaction {tx_id}"
    return row


def user_row(user_id: int) -> dict[str, Any]:
    async def get(conn: AsyncConnection) -> dict[str, Any] | None:
        return _first(await conn.execute(sa.select(users).where(users.c.id == user_id)))

    row = db(get)
    assert row is not None, f"no user {user_id}"
    return row


def click_sign(
    click_trans_id: int,
    service_id: str,
    paydoc: int,
    merchant_trans_id: str,
    amount: str,
    action: int,
    sign_time: str,
) -> str:
    key = f"{click_trans_id}{service_id}click-secret{merchant_trans_id}{amount}{action}{sign_time}"
    return hashlib.md5(key.encode(), usedforsecurity=False).hexdigest()


def click_complete_form(error: int = 0) -> dict[str, Any]:
    form: dict[str, Any] = {
        "click_trans_id": 500,
        "service_id": 12345,
        "click_paydoc_id": 600,
        "merchant_trans_id": ORDER_ID,
        "amount": "1000.0",
        "action": 0,
        "sign_time": "2026-12-08 10:00:00",
        "merchant_prepare_id": 500,
        "error": error,
        "error_note": "Success" if error == 0 else "Failed",
    }
    form["sign_string"] = click_sign(
        500, "12345", 600, ORDER_ID, "1000.0", 0, "2026-12-08 10:00:00"
    )
    return form


def payme_auth(password: str = "payme-secret") -> dict[str, str]:  # noqa: S107
    token = base64.b64encode(f"Paycom:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
