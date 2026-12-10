"""Sentry scrubber through the real init and a captured transport (template rules, 0008.22).

Each secret is built at run time. None may appear in the serialized envelope.
"""

import logging
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
from sentry_sdk import Transport
from sentry_sdk.envelope import Envelope

from tezmath_notification.shared import observability

DSN = "https://public@o0.ingest.sentry.io/1"
stdlib_log = logging.getLogger("tezmath_notification.scrub_test")


def _secret(tag: str) -> str:
    return f"{tag}-{uuid.uuid4().hex}"


def _token() -> str:
    return f"{uuid.uuid4().int % 10**9:09d}:{uuid.uuid4().hex}{uuid.uuid4().hex[:6]}"


def _id() -> str:
    return str(uuid.uuid4().int % 10**12)


class _Capture(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)


@pytest.fixture
def capture(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Capture]:
    transport = _Capture()
    real_init = sentry_sdk.init

    def init_with_capture(**kwargs: Any) -> None:
        kwargs["transport"] = transport
        real_init(**kwargs)

    monkeypatch.setattr(sentry_sdk, "init", init_with_capture)
    yield transport
    sentry_sdk.get_client().close()
    sentry_sdk.init()


def _assert_clean(capture: _Capture, secrets: list[str]) -> None:
    sentry_sdk.flush(timeout=5)
    data = b"".join(env.serialize() for env in capture.envelopes)
    leaked = [index for index, value in enumerate(secrets) if value.encode() in data]
    assert leaked == []  # the index only: the value itself is never printed
    assert any(env.items for env in capture.envelopes), "no event was sent"


def test_exception_text_with_a_token_in_a_url_is_redacted(capture: _Capture) -> None:
    observability.init_sentry(DSN)
    token = _token()
    try:
        raise RuntimeError(f"GET https://api.telegram.org/bot{token}/getMe failed")
    except RuntimeError:
        stdlib_log.exception("telegram call failed")
    _assert_clean(capture, [token])


def test_structlog_style_error_sends_no_user_or_chat_id(capture: _Capture) -> None:
    observability.init_sentry(DSN)
    user_id, chat_id = _id(), _id()
    stdlib_log.error({"event": "handler failed", "user_id": user_id, "chat_id": chat_id})
    _assert_clean(capture, [user_id, chat_id])


def test_stdlib_error_arguments_are_not_sent(capture: _Capture) -> None:
    observability.init_sentry(DSN)
    user_id, text = _id(), _secret("private-text")
    stdlib_log.error("user %s wrote %s", user_id, text)
    _assert_clean(capture, [user_id, text])


def test_a_database_url_password_in_an_error_text_is_redacted(capture: _Capture) -> None:
    observability.init_sentry(DSN)
    password = _secret("db-pass")
    url = f"postgresql://app:{password}@db.internal:5432/app"
    try:
        raise ConnectionError(f"could not connect to {url}")
    except ConnectionError:
        stdlib_log.exception("database connect failed")
    _assert_clean(capture, [password])


def test_configured_secrets_are_redacted_wherever_they_appear(capture: _Capture) -> None:
    key = _secret("internal-key")
    observability.init_sentry(DSN, secrets=[key])
    try:
        raise ValueError(f"header rejected: {key}")
    except ValueError:
        stdlib_log.exception("request rejected")
    _assert_clean(capture, [key])


def test_a_redis_url_with_only_a_password_is_redacted(capture: _Capture) -> None:
    observability.init_sentry(DSN)
    password = _secret("redis-pass")
    url = f"redis://:{password}@cache.internal:6379/0"
    try:
        raise ConnectionError(f"could not connect to {url}")
    except ConnectionError:
        stdlib_log.exception("cache connect failed")
    _assert_clean(capture, [password])
