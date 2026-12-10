"""Logging, Sentry and readiness state for the renderer service (0008.22)."""

import logging
import re
import time
from typing import Any

import sentry_sdk
from prometheus_client import CollectorRegistry, Counter, Gauge
from sentry_sdk.integrations.logging import LoggingIntegration

from tezmath_renderer.shared.logging_setup import configure_logging as configure_logging

READY_MAX_AGE_S = 300.0

registry = CollectorRegistry()
HTTP_REQUESTS = Counter(
    "renderer_http_requests_total",
    "HTTP requests by route template and status class",
    ["route", "status"],
    registry=registry,
)
STORE_UP = Gauge(
    "renderer_store_up", "1 when the last object store check passed", registry=registry
)

_TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")
_store_ok_at: float | None = None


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


def mark_store_ok() -> None:
    global _store_ok_at
    _store_ok_at = time.monotonic()
    STORE_UP.set(1)


def mark_store_down() -> None:
    global _store_ok_at
    _store_ok_at = None
    STORE_UP.set(0)


def is_ready() -> bool:
    """Reads the recorded state only; never calls the database or Telegram."""
    return _store_ok_at is not None and time.monotonic() - _store_ok_at < READY_MAX_AGE_S
