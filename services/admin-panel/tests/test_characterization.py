"""Characterization of the broadcast router (HTTP level; the broker is replaced by a fake).

Database behaviour is pinned in test_db_characterization.py. Runs unchanged before and after the port.
"""

import json
import os
from typing import Any

os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")

import aio_pika
import pytest
from fastapi.testclient import TestClient

from admin_panel.modules.auth.application.service import create_token
from admin_panel.runtime.app import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token('admin')}"}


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
