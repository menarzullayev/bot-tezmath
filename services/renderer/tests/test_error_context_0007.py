"""A route that raises: the error line the server writes carries request_id, method and path
(standard 0007, line 13).

The exception leaves the route, so the line is written after the request middleware has unwound,
by the server. It is checked through a real uvicorn server on the real app; the status 500 is also
checked through the test client (raise_server_exceptions=False).
"""

import http.client
import io
import json
import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
import uvicorn
from fastapi.testclient import TestClient

from tezmath_renderer.runtime.app import app
from tezmath_renderer.shared.logging_setup import configure_logging

ROUTE = "/_test/raise"


async def _raising_route() -> dict[str, str]:
    raise RuntimeError("route failed on purpose")


@pytest.fixture
def raising_route() -> Iterator[None]:
    app.add_api_route(ROUTE, _raising_route, methods=["GET"])
    try:
        yield
    finally:
        app.router.routes.pop()


def test_status_500_through_the_test_client(raising_route: None) -> None:
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get(ROUTE).status_code == 500


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_the_server_error_line_carries_request_id_method_and_path(
    monkeypatch: pytest.MonkeyPatch, raising_route: None
) -> None:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)
    port = _free_port()
    # log_config=None: uvicorn's records go to our root chain (the production intent, see the PR)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    request_id = "rid-error-context-0007"
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request("GET", ROUTE, headers={"X-Request-ID": request_id})
        response = connection.getresponse()
        response.read()
        assert response.status == 500
        connection.close()
    finally:
        server.should_exit = True
        thread.join(10)

    records: list[dict[str, Any]] = [
        json.loads(line) for line in out.getvalue().splitlines() if line.strip()
    ]
    errors = [
        r
        for r in records
        if r.get("level") == "error" and "Exception in ASGI application" in str(r.get("event"))
    ]
    assert errors, out.getvalue()[:800]
    error = errors[0]
    assert error["request_id"] == request_id
    assert error["method"] == "GET"
    assert error["path"] == ROUTE
