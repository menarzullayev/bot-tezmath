"""Characterization of the users, analytics and payments routers on a real database (0008.45).

The tests seed the tables admin-panel reads (users and solutions belong to other services,
transactions to payment) and assert the HTTP responses. Runs against DATABASE_URL on PostgreSQL,
MySQL or SQLite (0008.43).
"""

import asyncio
import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from admin_panel.modules.auth.application.service import create_token
from admin_panel.runtime.app import app
from admin_panel.shared.db import async_url
from admin_panel.shared.schema import metadata, solutions, transactions, users

TEST_DB = os.environ["DATABASE_URL"]


def db[T](fn: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    """Run fn in one transaction on the test database, creating the stand-in tables first."""

    async def run() -> T:
        engine = create_async_engine(async_url(TEST_DB), poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(metadata.create_all)
                return await fn(conn)
        finally:
            await engine.dispose()

    return asyncio.run(run())


async def _reset(conn: AsyncConnection) -> None:
    for table in (transactions, solutions, users):
        await conn.execute(sa.delete(table))


@pytest.fixture
def client() -> TestClient:
    from admin_panel.shared import db as db_module

    db_module._engine = None
    db(_reset)
    with TestClient(app) as test_client:
        yield test_client
    db_module._engine = None


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token('admin')}"}


def _user(telegram_id: int, username: str, premium: bool = False) -> int:
    now = datetime.now(UTC)

    async def add(conn: AsyncConnection) -> int:
        result = await conn.execute(
            sa.insert(users).values(
                telegram_id=telegram_id,
                username=username,
                full_name=username.upper(),
                is_premium=premium,
                is_banned=False,
                created_at=now,
                updated_at=now,
            )
        )
        return int(result.inserted_primary_key[0])

    return db(add)


def _solution(user_id: int, rating: float | None) -> None:
    async def add(conn: AsyncConnection) -> None:
        await conn.execute(
            sa.insert(solutions).values(
                user_id=user_id, rating=rating, created_at=datetime.now(UTC)
            )
        )

    db(add)


def _tx(tx_id: str, user_id: int, status: str, amount: int = 1000) -> None:
    async def add(conn: AsyncConnection) -> None:
        await conn.execute(
            sa.insert(transactions).values(
                id=tx_id,
                user_id=user_id,
                amount=amount,
                method="click",
                status=status,
                created_at=datetime.now(UTC),
            )
        )

    db(add)


def _user_row(user_id: int) -> dict[str, Any]:
    async def get(conn: AsyncConnection) -> dict[str, Any]:
        row = (await conn.execute(sa.select(users).where(users.c.id == user_id))).first()
        assert row is not None
        return dict(row._mapping)

    return db(get)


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
    assert _user_row(uid)["is_banned"] is True


# --- analytics --------------------------------------------------------------


def test_analytics_overview_shape(client: TestClient, auth: dict[str, str]) -> None:
    u1 = _user(1, "a", premium=True)
    u2 = _user(2, "b")
    _user(3, "c")
    _solution(u1, 3.0)
    _solution(u1, 5.0)
    _solution(u2, None)
    _tx("t1", u1, "completed", 1000)
    _tx("t2", u1, "completed", 500)
    _tx("t3", u1, "pending", 700)
    data = client.get("/api/v1/analytics/overview", headers=auth).json()
    assert data["users"] == {"total": 3, "premium": 1, "today_new": 3, "week_new": 3}
    assert data["solutions"]["total"] == 3
    assert data["solutions"]["today"] == 3
    assert data["revenue"] == {"monthly": 1500, "total": 1500}


def test_analytics_daily_counts_solutions_per_day(client: TestClient, auth: dict[str, str]) -> None:
    u1 = _user(1, "a")
    u2 = _user(2, "b")
    _solution(u1, 3.0)
    _solution(u1, 4.0)
    _solution(u2, 5.0)
    data = client.get("/api/v1/analytics/daily?days=7", headers=auth).json()
    assert len(data) == 1
    assert data[0]["solutions"] == 3
    assert data[0]["active_users"] == 2


# --- payments ---------------------------------------------------------------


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
