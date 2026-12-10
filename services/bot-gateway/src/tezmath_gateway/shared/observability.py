"""Logging, Sentry and readiness state for the bot-gateway bot (0008.22, 0008.11c)."""

import logging
import re
import time
from typing import Any

import sentry_sdk
from prometheus_client import CollectorRegistry, Counter, Gauge
from sentry_sdk.integrations.logging import LoggingIntegration

from tezmath_gateway.shared.logging_setup import configure_logging as configure_logging

READY_MAX_AGE_S = 300.0
TELEGRAM_MAX_AGE_S = 300.0  # the last successful Telegram call, as TezEmojiBot's model

registry = CollectorRegistry()
HTTP_REQUESTS = Counter(
    "bot_gateway_http_requests_total",
    "HTTP requests by route template and status class",
    ["route", "status"],
    registry=registry,
)
DB_UP = Gauge("bot_gateway_db_up", "1 when the last database connect succeeded", registry=registry)

_TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")
_db_ok_at: float | None = None
_telegram_ok_at: float | None = None


def scrub(value: str) -> str:
    return _TOKEN.sub("[redacted-token]", value)


def _before_send(event: Any, _hint: Any) -> Any:
    # Log arguments can carry user ids and tokens: keep the message template only.
    if "logentry" in event:
        event["logentry"]["params"] = []
        event["logentry"]["message"] = scrub(str(event["logentry"].get("message", "")))
    if "message" in event:
        event["message"] = scrub(str(event["message"]))
    return event


def init_sentry(dsn: str) -> None:
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        before_send=_before_send,
        # Handlers catch and log their errors: this is what sends them (level=None: no breadcrumbs).
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
        # No frame variables, cookies, URL params, request bodies or queues (template guard).
        data_collection={
            "user_info": False,
            "stack_frame_variables": False,
            "http_bodies": [],
            "cookies": {"mode": "off"},
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "queues": False,
        },
        max_breadcrumbs=0,
        auto_enabling_integrations=False,
        traces_sample_rate=0.0,
    )


def mark_db_ok() -> None:
    global _db_ok_at
    _db_ok_at = time.monotonic()
    DB_UP.set(1)


def mark_db_down() -> None:
    global _db_ok_at
    _db_ok_at = None
    DB_UP.set(0)


def mark_telegram_ok() -> None:
    global _telegram_ok_at
    _telegram_ok_at = time.monotonic()


def telegram_healthy() -> bool:
    return _telegram_ok_at is not None and time.monotonic() - _telegram_ok_at < TELEGRAM_MAX_AGE_S


def is_ready() -> bool:
    """Reads the recorded state only; never calls the database or Telegram."""
    return (
        _db_ok_at is not None
        and time.monotonic() - _db_ok_at < READY_MAX_AGE_S
        and telegram_healthy()
    )
