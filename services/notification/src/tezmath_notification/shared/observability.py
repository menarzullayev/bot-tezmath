"""Logging, Sentry and readiness state for the notification worker (0008.22)."""

import logging
import re
import time
from typing import Any

import sentry_sdk
import structlog
from prometheus_client import CollectorRegistry, Counter, Gauge
from sentry_sdk.integrations.logging import LoggingIntegration

READY_MAX_AGE_S = 300.0

registry = CollectorRegistry()
HTTP_REQUESTS = Counter(
    "notification_http_requests_total",
    "HTTP requests by route template and status class",
    ["route", "status"],
    registry=registry,
)
DB_UP = Gauge("notification_db_up", "1 when the last database connect succeeded", registry=registry)

_TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")
_db_ok_at: float | None = None


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )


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
        integrations=[LoggingIntegration(event_level=logging.ERROR)],
        before_send=_before_send,
    )


def mark_db_ok() -> None:
    global _db_ok_at
    _db_ok_at = time.monotonic()
    DB_UP.set(1)


def mark_db_down() -> None:
    global _db_ok_at
    _db_ok_at = None
    DB_UP.set(0)


def is_ready() -> bool:
    """Reads the recorded state only; never calls the database or Telegram."""
    return _db_ok_at is not None and time.monotonic() - _db_ok_at < READY_MAX_AGE_S
