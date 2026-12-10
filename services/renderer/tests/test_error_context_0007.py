"""A route that raises answers 500 (standard 0007, line 13). The error line the server writes is
checked in test_uvicorn_logs_0007.py, through the real uvicorn command."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tezmath_renderer.runtime.app import app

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
