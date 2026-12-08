"""Shared test helpers: real database rows and HTTP request builders (0008.45).

The tests seed and read a real PostgreSQL database (DATABASE_URL). Nothing here patches the
driver, so the same assertions hold before and after the SQLAlchemy port.
"""

import asyncio
import base64
import hashlib
import os
from typing import Any

import asyncpg

os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ.setdefault("PAYME_MERCHANT_ID", "merchant-1")
os.environ.setdefault("PAYME_SECRET_KEY", "payme-secret")
os.environ.setdefault("CLICK_MERCHANT_ID", "click-merchant")
os.environ.setdefault("CLICK_SERVICE_ID", "click-service")
os.environ.setdefault("CLICK_SECRET_KEY", "click-secret")

TEST_DB = os.environ.get("DATABASE_URL", "")
INTERNAL = {"X-Internal-Key": "test-internal-key"}
ORDER_ID = "11111111-2222-3333-4444-555555555555"

# payment owns `transactions`; `users` belongs to bot-gateway (0008.45) and is declared here only
# so the foreign key and the grant can be checked.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    subscription_end TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount INT NOT NULL,
    method VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    period VARCHAR(16) NOT NULL DEFAULT 'monthly',
    payme_id TEXT,
    cancel_time TIMESTAMPTZ,
    perform_time TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


async def _run(sql: str, *args: Any) -> list[asyncpg.Record]:
    conn = await asyncpg.connect(TEST_DB)
    try:
        await conn.execute(SCHEMA)
        return await conn.fetch(sql, *args)
    finally:
        await conn.close()


def db(sql: str, *args: Any) -> list[asyncpg.Record]:
    return asyncio.run(_run(sql, *args))


def reset_db() -> None:
    db("TRUNCATE transactions, users RESTART IDENTITY CASCADE")


def add_user(telegram_id: int = 42, premium: bool = False, end: Any = None) -> int:
    row = db(
        "INSERT INTO users (telegram_id, is_premium, subscription_end) "
        "VALUES ($1, $2, $3) RETURNING id",
        telegram_id,
        premium,
        end,
    )
    return int(row[0]["id"])


def add_order(
    user_id: int,
    tx_id: str = ORDER_ID,
    status: str = "pending",
    payme_id: str | None = None,
) -> None:
    db(
        "INSERT INTO transactions (id, user_id, amount, method, status, period, payme_id) "
        "VALUES ($1, $2, 1000, 'click', $3, 'monthly', $4)",
        tx_id,
        user_id,
        status,
        payme_id,
    )


def tx_row(tx_id: str) -> asyncpg.Record:
    return db("SELECT * FROM transactions WHERE id = $1", tx_id)[0]


def user_row(user_id: int) -> asyncpg.Record:
    return db("SELECT * FROM users WHERE id = $1", user_id)[0]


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
