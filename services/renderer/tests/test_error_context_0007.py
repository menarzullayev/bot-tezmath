"""A failing route through the real ASGI app logs its error with request_id, method and path
(standard 0007, line 13)."""

import io
import json
import logging
import uuid
from typing import Any

import pytest
import structlog
from fastapi.testclient import TestClient

from tezmath_renderer.runtime.app import app
from tezmath_renderer.shared.logging_setup import configure_logging

logger = logging.getLogger("tezmath_renderer.error_context_test")


async def _failing_route() -> dict[str, str]:
    try:
        raise RuntimeError("route failed on purpose")
    except RuntimeError:
        logger.exception("failing route")
    return {"status": "handled"}


def test_error_in_a_route_is_logged_with_request_id_method_and_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)
    app.add_api_route("/_test/failing", _failing_route, methods=["GET"])
    request_id = uuid.uuid4().hex[:12]
    try:
        with TestClient(app) as client:
            response = client.get("/_test/failing", headers={"X-Request-ID": request_id})
    finally:
        app.router.routes.pop()
    assert response.status_code == 200
    records: list[dict[str, Any]] = [
        json.loads(line) for line in out.getvalue().splitlines() if line.strip()
    ]
    errors = [
        r
        for r in records
        if r.get("level") == "error"
        and "failing route" in str(r.get("event", r.get("message", "")))
    ]
    assert errors, out.getvalue()[:500]
    error = errors[0]
    assert error["request_id"] == request_id
    assert error["method"] == "GET"
    assert error["path"] == "/_test/failing"
