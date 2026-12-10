"""Logging, Sentry and readiness state for the admin-panel service (0008.22)."""

import logging
import re
import time
from collections.abc import Iterable
from typing import Any

import sentry_sdk
from prometheus_client import CollectorRegistry, Counter, Gauge
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.types import Event, Hint

from admin_panel.shared.logging_setup import configure_logging as configure_logging

READY_MAX_AGE_S = 300.0

registry = CollectorRegistry()
HTTP_REQUESTS = Counter(
    "admin_panel_http_requests_total",
    "HTTP requests by route template and status class",
    ["route", "status"],
    registry=registry,
)
DB_UP = Gauge("admin_panel_db_up", "1 when the last database connect succeeded", registry=registry)

# Bot API tokens (as the template matches them) and user:password@ in any URL, e.g. database URLs.
_TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
_URL_PASSWORD = re.compile(r"(://[^:/@\s]*:)[^@\s/]+(@)")
_secrets: list[str] = []  # the service's own secret values, set by init_sentry
_db_ok_at: float | None = None


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        value = _TOKEN.sub("[token]", value)
        value = _URL_PASSWORD.sub(r"\1[redacted]\2", value)
        for secret in _secrets:
            value = value.replace(secret, "[redacted]")
        return value
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def scrub(event: Event, hint: Hint) -> Event:
    # Log arguments carry user and chat ids: keep only the message template. A structlog record
    # holds its whole event dict as the message, so keep only the event name there.
    entry = event.get("logentry")
    if entry:
        record = (hint or {}).get("log_record")
        if record is not None and isinstance(record.msg, dict):
            message = str(record.msg.get("event", ""))
        else:
            message = str(entry.get("message", ""))
        event["logentry"] = {"message": message}
    event.pop("extra", None)
    cleaned: Event = _redact(event)
    return cleaned


def init_sentry(dsn: str, secrets: Iterable[str] = ()) -> None:
    _secrets[:] = sorted({s for s in secrets if len(s) >= 8}, key=len, reverse=True)
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        before_send=scrub,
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


def is_ready() -> bool:
    """Reads the recorded state only; never calls the database or Telegram."""
    return _db_ok_at is not None and time.monotonic() - _db_ok_at < READY_MAX_AGE_S


def route_uvicorn_logs_through_root() -> None:
    """uvicorn installs its own handlers before it imports the app, so its error and access lines
    would bypass this module's JSON chain (no request_id, no masking). They go to the root logger
    instead; levels are left as uvicorn set them."""
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
