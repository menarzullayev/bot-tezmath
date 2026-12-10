"""Renderer readiness is the object store answer: any answer below 500 means up (a 403 is a key that
may only write), a 5xx or no answer means down. The check never waits longer than its timeout."""

import asyncio
from typing import Any

import pytest
from botocore.exceptions import ClientError

from tezmath_renderer.modules.rendering.infrastructure import s3
from tezmath_renderer.shared import observability


class _Client:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome

    def head_bucket(self, **_kwargs: Any) -> dict[str, Any]:
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return {"ResponseMetadata": {"HTTPStatusCode": self.outcome}}


def _client_error(status: int) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": str(status), "Message": "x"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },
        "HeadBucket",
    )


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Any:
    def answer(outcome: Any) -> None:
        monkeypatch.setattr(s3, "_check_client", lambda: _Client(outcome))
        monkeypatch.setattr(s3, "_warned_status", set())

    return answer


async def test_200_is_up(store: Any) -> None:
    store(200)
    assert await s3.check_live() is True
    assert observability.is_ready()
    observability.mark_store_down()


async def test_403_is_up_because_the_store_answered(store: Any) -> None:
    store(_client_error(403))
    assert await s3.check_live() is True
    assert observability.is_ready()
    observability.mark_store_down()


async def test_503_is_down(store: Any) -> None:
    store(_client_error(503))
    assert await s3.check_live() is False
    assert not observability.is_ready()


async def test_no_answer_is_down(store: Any) -> None:
    store(ConnectionError("store unreachable"))
    assert await s3.check_live() is False
    assert not observability.is_ready()


async def test_a_hung_store_times_out_and_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s3, "STORE_TIMEOUT_S", 0.05)

    class _Hung:
        def head_bucket(self, **_kwargs: Any) -> None:
            import time

            time.sleep(0.5)

    monkeypatch.setattr(s3, "_check_client", lambda: _Hung())
    assert await asyncio.wait_for(s3.check_live(), timeout=5) is False
    assert not observability.is_ready()


def test_the_check_client_is_built_once_with_short_timeouts_and_no_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[dict[str, Any]] = []

    def fake_client(_service: str, **kwargs: Any) -> object:
        built.append(kwargs)
        return object()

    monkeypatch.setattr(s3.boto3, "client", fake_client)
    s3._check_client.cache_clear()
    try:
        first = s3._check_client()
        assert s3._check_client() is first
    finally:
        s3._check_client.cache_clear()
    assert len(built) == 1
    config = built[0]["config"]
    assert config.connect_timeout == s3.STORE_TIMEOUT_S
    assert config.read_timeout == s3.STORE_TIMEOUT_S
    assert config.retries == {"max_attempts": 0}
