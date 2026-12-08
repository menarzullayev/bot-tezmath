"""Observability endpoints and scrubbing for the renderer service (0008.22)."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from fastapi.testclient import TestClient

from tezmath_renderer.runtime.app import app
from tezmath_renderer.shared import observability


def test_ready_is_503_until_db_recorded_ok():
    observability.mark_not_ready()
    assert TestClient(app).get("/ready").status_code == 503


def test_ready_is_200_after_recorded_db_ok():
    observability.mark_ready()
    resp = TestClient(app).get("/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}
    observability.mark_not_ready()


def test_metrics_exposes_request_counter_with_route_template():
    client = TestClient(app)
    client.get("/health")
    body = client.get("/metrics").text
    assert "renderer_http_requests_total" in body
    assert 'route="/health"' in body


def test_scrub_redacts_bot_token_and_before_send_drops_params():
    token = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"
    assert observability.scrub(f"token={token}") == "token=[redacted-token]"
    event = {"logentry": {"message": "user %s", "params": [42]}}
    out = observability._before_send(event, {})
    assert out["logentry"]["params"] == []
