"""Characterization of the users, analytics and payments routers on a real database (0008.45).

The tests seed the stand-in tables that admin-panel reads (users and solutions belong to other
services; transactions to payment) and assert the HTTP responses. Runs against DATABASE_URL.
"""

import asyncio
import os
from typing import Any

os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://ci:ci@127.0.0.1:15460/ci_admin")

import asyncpg
import pytest
from fastapi.testclient import TestClient

from admin_panel.modules.auth.application.service import create_token
from admin_panel.runtime.app import app

TEST_DB = os.environ["DATABASE_URL"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username TEXT,
    full_name TEXT,
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    is_banned BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS solutions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    rating REAL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount INT NOT NULL,
    method VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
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


@pytest.fixture
def client() -> TestClient:
    from admin_panel.shared import db as db_module

    db_module._pool = None
    db("TRUNCATE transactions, solutions, users RESTART IDENTITY")
    with TestClient(app) as test_client:
        yield test_client
    db_module._pool = None


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token('admin')}"}


def _user(telegram_id: int, username: str, premium: bool = False) -> int:
    row = db(
        "INSERT INTO users (telegram_id, username, full_name, is_premium) "
        "VALUES ($1, $2, $3, $4) RETURNING id",
        telegram_id,
        username,
        username.upper(),
        premium,
    )
    return int(row[0]["id"])


# --- auth -------------------------------------------------------------------


def test_users_list_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/users").status_code == 401


def test_analytics_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/analytics/overview").status_code == 401


# --- users ------------------------------------------------------------------


def test_users_list_defaults(client: TestClient, auth: dict[str, str]) -> None:
    _user(10, "a")
    data = client.get("/api/v1/users", headers=auth).json()
    assert data["total"] == 1
    assert data["page"] == 1
    assert [item["username"] for item in data["items"]] == ["a"]


def test_users_list_search_and_premium_filter(client: TestClient, auth: dict[str, str]) -> None:
    _user(1, "bob", premium=True)
    _user(2, "bobby", premium=False)
    _user(3, "alice", premium=True)
    data = client.get(
        "/api/v1/users?page=1&per_page=10&search=bob&is_premium=true", headers=auth
    ).json()
    assert data["total"] == 1
    assert [item["username"] for item in data["items"]] == ["bob"]


def test_users_list_rejects_bad_per_page(client: TestClient, auth: dict[str, str]) -> None:
    assert client.get("/api/v1/users?per_page=500", headers=auth).status_code == 422


def test_user_ban_toggle(client: TestClient, auth: dict[str, str]) -> None:
    uid = _user(5, "e")
    resp = client.patch(f"/api/v1/users/{uid}/ban?banned=true", headers=auth)
    assert resp.json() == {"ok": True}
    assert db("SELECT is_banned FROM users WHERE id = $1", uid)[0]["is_banned"] is True


# --- analytics --------------------------------------------------------------


def test_analytics_overview_shape(client: TestClient, auth: dict[str, str]) -> None:
    u1 = _user(1, "a", premium=True)
    u2 = _user(2, "b")
    _user(3, "c")
    db("INSERT INTO solutions (user_id, rating) VALUES ($1, 3), ($1, 5), ($2, NULL)", u1, u2)
    db(
        "INSERT INTO transactions (id, user_id, amount, method, status) VALUES "
        "('t1', $1, 1000, 'click', 'completed'), ('t2', $1, 500, 'payme', 'completed'), "
        "('t3', $1, 700, 'click', 'pending')",
        u1,
    )
    data = client.get("/api/v1/analytics/overview", headers=auth).json()
    assert data["users"] == {"total": 3, "premium": 1, "today_new": 3, "week_new": 3}
    assert data["solutions"]["total"] == 3
    assert data["solutions"]["today"] == 3
    assert data["revenue"] == {"monthly": 1500, "total": 1500}


def test_analytics_daily_counts_solutions_per_day(client: TestClient, auth: dict[str, str]) -> None:
    u1 = _user(1, "a")
    u2 = _user(2, "b")
    db("INSERT INTO solutions (user_id, rating) VALUES ($1, 3), ($1, 4), ($2, 5)", u1, u2)
    data = client.get("/api/v1/analytics/daily?days=7", headers=auth).json()
    assert len(data) == 1
    assert data[0]["solutions"] == 3
    assert data[0]["active_users"] == 2


# --- payments ---------------------------------------------------------------


def _tx(tx_id: str, user_id: int, status: str) -> None:
    db(
        "INSERT INTO transactions (id, user_id, amount, method, status) "
        "VALUES ($1, $2, 1000, 'click', $3)",
        tx_id,
        user_id,
        status,
    )


def test_payments_list_without_status(client: TestClient, auth: dict[str, str]) -> None:
    uid = _user(1, "a")
    _tx("t1", uid, "completed")
    _tx("t2", uid, "pending")
    data = client.get("/api/v1/payments", headers=auth).json()
    assert data["total"] == 2
    assert data["page"] == 1
    assert {item["id"] for item in data["items"]} == {"t1", "t2"}
    assert data["items"][0]["username"] == "a"


def test_payments_list_with_status_filter(client: TestClient, auth: dict[str, str]) -> None:
    uid = _user(1, "a")
    _tx("t1", uid, "completed")
    _tx("t2", uid, "pending")
    data = client.get("/api/v1/payments?status=completed&per_page=5&page=1", headers=auth).json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == ["t1"]
