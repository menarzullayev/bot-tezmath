"""Characterization tests for the admin panel routers (users, analytics, payments, broadcast).

HTTP-level only; asyncpg and aio_pika are replaced by fakes, so the same tests run before and
after the L3 move (only the app import line changes).
"""

import json
import os
from typing import Any

os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")

import aio_pika
import asyncpg
import pytest
from fastapi.testclient import TestClient

from admin_panel.modules.auth.application.service import create_token
from admin_panel.runtime.app import app


class FakePool:
    def __init__(self) -> None:
        self.fetch_results: list[Any] = []
        self.fetchrow_results: list[Any] = []
        self.fetchval_results: list[Any] = []
        self.calls: list[tuple[str, str, tuple[Any, ...]]] = []

    def reset(self) -> None:
        self.fetch_results = []
        self.fetchrow_results = []
        self.fetchval_results = []
        self.calls = []

    def acquire(self) -> _Acquire:
        return _Acquire(self)


class _FakeConn:
    def __init__(self, pool: FakePool) -> None:
        self.pool = pool

    async def fetch(self, sql: str, *args: Any) -> list[Any]:
        self.pool.calls.append(("fetch", sql, args))
        return self.pool.fetch_results.pop(0)

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        self.pool.calls.append(("fetchrow", sql, args))
        return self.pool.fetchrow_results.pop(0)

    async def fetchval(self, sql: str, *args: Any) -> Any:
        self.pool.calls.append(("fetchval", sql, args))
        return self.pool.fetchval_results.pop(0)

    async def execute(self, sql: str, *args: Any) -> str:
        self.pool.calls.append(("execute", sql, args))
        return "OK"


class _Acquire:
    def __init__(self, pool: FakePool) -> None:
        self.conn = _FakeConn(pool)

    async def __aenter__(self) -> _FakeConn:
        return self.conn

    async def __aexit__(self, *exc: object) -> None:
        return None


FAKE = FakePool()


async def _fake_create_pool(**_kwargs: Any) -> FakePool:
    return FAKE


@pytest.fixture(autouse=True)
def fake_db(monkeypatch: pytest.MonkeyPatch) -> FakePool:
    monkeypatch.setattr(asyncpg, "create_pool", _fake_create_pool)
    FAKE.reset()
    return FAKE


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token('admin')}"}


# --- users ------------------------------------------------------------------


def test_users_list_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/users").status_code == 401


def test_users_list_defaults(client: TestClient, auth: dict[str, str], fake_db: FakePool) -> None:
    fake_db.fetch_results = [
        [
            {
                "id": 1,
                "telegram_id": 10,
                "username": "a",
                "full_name": "A",
                "is_premium": False,
                "is_banned": False,
                "created_at": "x",
            }
        ]
    ]
    fake_db.fetchval_results = [1]
    data = client.get("/api/v1/users", headers=auth).json()
    assert data["total"] == 1
    assert data["page"] == 1
    assert data["items"][0]["id"] == 1
    kind, sql, args = fake_db.calls[0]
    assert kind == "fetch"
    assert "FROM users" in sql
    assert "WHERE" not in sql
    assert args == (50, 0)
    assert fake_db.calls[1][0] == "fetchval"


def test_users_list_search_and_premium_filter(
    client: TestClient, auth: dict[str, str], fake_db: FakePool
) -> None:
    fake_db.fetch_results = [[]]
    fake_db.fetchval_results = [0]
    data = client.get(
        "/api/v1/users?page=2&per_page=10&search=bob&is_premium=true", headers=auth
    ).json()
    assert data == {"total": 0, "page": 2, "items": []}
    _, sql, args = fake_db.calls[0]
    assert "ILIKE $1 OR username ILIKE $1" in sql
    assert "is_premium = $2" in sql
    assert args == ("%bob%", True, 10, 10)


def test_users_list_rejects_bad_per_page(client: TestClient, auth: dict[str, str]) -> None:
    assert client.get("/api/v1/users?per_page=500", headers=auth).status_code == 422


def test_user_ban_toggle(client: TestClient, auth: dict[str, str], fake_db: FakePool) -> None:
    resp = client.patch("/api/v1/users/5/ban?banned=true", headers=auth)
    assert resp.json() == {"ok": True}
    _, sql, args = fake_db.calls[0]
    assert "UPDATE users SET is_banned" in sql
    assert args == (True, 5)


# --- analytics --------------------------------------------------------------


def test_analytics_overview_shape(
    client: TestClient, auth: dict[str, str], fake_db: FakePool
) -> None:
    fake_db.fetchrow_results = [
        {"total": 10, "premium": 2, "today_new": 1, "week_new": 3},
        {"total": 50, "today": 4, "avg_rating": 4.5},
        {"monthly": 1000, "total": 9000},
    ]
    data = client.get("/api/v1/analytics/overview", headers=auth).json()
    assert data == {
        "users": {"total": 10, "premium": 2, "today_new": 1, "week_new": 3},
        "solutions": {"total": 50, "today": 4, "avg_rating": 4.5},
        "revenue": {"monthly": 1000, "total": 9000},
    }
    assert [c[0] for c in fake_db.calls] == ["fetchrow", "fetchrow", "fetchrow"]


def test_analytics_daily_passes_days_as_text(
    client: TestClient, auth: dict[str, str], fake_db: FakePool
) -> None:
    fake_db.fetch_results = [[{"date": "2026-12-01", "solutions": 3, "active_users": 2}]]
    data = client.get("/api/v1/analytics/daily?days=7", headers=auth).json()
    assert data == [{"date": "2026-12-01", "solutions": 3, "active_users": 2}]
    assert fake_db.calls[0][2] == ("7",)


def test_analytics_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/analytics/overview").status_code == 401


# --- payments ---------------------------------------------------------------


def test_payments_list_without_status(
    client: TestClient, auth: dict[str, str], fake_db: FakePool
) -> None:
    fake_db.fetch_results = [[]]
    fake_db.fetchval_results = [0]
    data = client.get("/api/v1/payments", headers=auth).json()
    assert data == {"total": 0, "page": 1, "items": []}
    _, sql, args = fake_db.calls[0]
    assert "JOIN users u ON u.id = t.user_id" in sql
    assert args == (50, 0)


def test_payments_list_with_status_filter(
    client: TestClient, auth: dict[str, str], fake_db: FakePool
) -> None:
    fake_db.fetch_results = [[{"id": "t1", "status": "completed"}]]
    fake_db.fetchval_results = [1]
    data = client.get("/api/v1/payments?status=completed&per_page=5&page=3", headers=auth).json()
    assert data["items"] == [{"id": "t1", "status": "completed"}]
    _, sql, args = fake_db.calls[0]
    assert "WHERE t.status = $1" in sql
    assert args == ("completed", 5, 10)


# --- broadcast --------------------------------------------------------------


class _FakeExchange:
    def __init__(self, sink: list[tuple[aio_pika.Message, str]]) -> None:
        self.sink = sink

    async def publish(self, message: aio_pika.Message, routing_key: str) -> None:
        self.sink.append((message, routing_key))


class _FakeChannel:
    def __init__(
        self, sink: list[tuple[aio_pika.Message, str]], declared: list[tuple[str, bool]]
    ) -> None:
        self.default_exchange = _FakeExchange(sink)
        self.declared = declared

    async def declare_queue(self, name: str, durable: bool) -> None:
        self.declared.append((name, durable))


class _FakeConnection:
    def __init__(
        self, sink: list[tuple[aio_pika.Message, str]], declared: list[tuple[str, bool]]
    ) -> None:
        self.sink = sink
        self.declared = declared

    async def __aenter__(self) -> _FakeConnection:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def channel(self) -> _FakeChannel:
        return _FakeChannel(self.sink, self.declared)


@pytest.fixture
def broker(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"published": [], "declared": [], "url": None, "fail": False}

    async def fake_connect(url: str, **_kwargs: Any) -> _FakeConnection:
        state["url"] = url
        if state["fail"]:
            raise OSError("broker down")
        return _FakeConnection(state["published"], state["declared"])

    monkeypatch.setattr(aio_pika, "connect_robust", fake_connect)
    return state


def test_broadcast_rejects_blank_message(
    client: TestClient, auth: dict[str, str], broker: dict[str, Any]
) -> None:
    resp = client.post("/api/v1/broadcast", headers=auth, json={"message": "   "})
    assert resp.status_code == 400
    assert resp.json() == {"detail": "Message cannot be empty"}
    assert broker["published"] == []


def test_broadcast_publishes_durable_job(
    client: TestClient, auth: dict[str, str], broker: dict[str, Any]
) -> None:
    resp = client.post(
        "/api/v1/broadcast", headers=auth, json={"message": "hi", "target": "premium"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    assert len(data["job_id"]) == 36
    assert broker["declared"] == [("notification.broadcast", True)]
    ((message, routing_key),) = broker["published"]
    assert routing_key == "notification.broadcast"
    assert json.loads(message.body) == {
        "job_id": data["job_id"],
        "message": "hi",
        "target": "premium",
    }


def test_broadcast_default_target_is_all(
    client: TestClient, auth: dict[str, str], broker: dict[str, Any]
) -> None:
    client.post("/api/v1/broadcast", headers=auth, json={"message": "hello"})
    message, _ = broker["published"][0]
    assert json.loads(message.body)["target"] == "all"


def test_broadcast_broker_error_is_500(
    client: TestClient, auth: dict[str, str], broker: dict[str, Any]
) -> None:
    broker["fail"] = True
    resp = client.post("/api/v1/broadcast", headers=auth, json={"message": "hi"})
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Queue error"}
