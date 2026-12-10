"""The uvicorn command as the Dockerfile runs it, in a child process: its error and access
lines go through the JSON chain with request_id, method and path; nothing is written twice."""

import http.client
import json
import multiprocessing
import os
import socket
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

TESTS = Path(__file__).parent
# CI runs pytest with --import-mode=importlib, which does not put the tests folder on sys.path
sys.path.insert(0, str(TESTS))


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    from uvicorn_cli_runner import run_uvicorn_cli

    port, probe_port = _free_port(), _free_port()
    log = tmp_path / "server.log"
    monkeypatch.setenv("PROBE_PORT", str(probe_port))
    monkeypatch.setenv(
        "PYTHONPATH", os.pathsep.join([str(TESTS), os.environ.get("PYTHONPATH", "")])
    )
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    for name, value in {
        "DATABASE_URL": "postgresql://u:p@localhost:5432/d",
        "RABBITMQ_URL": "amqp://guest:guest@localhost:5672/",
        "JWT_SECRET": "test-secret-test-secret-test-secret-0123",
    }.items():
        monkeypatch.setenv(name, value)
    # the same command line as the Dockerfile's CMD, run by uvicorn's own entry point in a child
    context = multiprocessing.get_context("spawn")
    argv = ["uvicorn_failing_app:app", "--host", "127.0.0.1", "--port", str(port)]
    process = context.Process(target=run_uvicorn_cli, args=(str(log), argv))
    process.start()
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if log.exists() and "Uvicorn running" in log.read_text(encoding="utf-8"):
            break
        time.sleep(0.2)
    try:
        yield {"port": port, "log": log, "process": process}
    finally:
        process.terminate()
        process.join(15)


def test_error_and_access_lines_of_the_real_command_are_json_with_request_context(
    server: Any,
) -> None:
    rid = "rid-uvicorn-0007"
    connection = http.client.HTTPConnection("127.0.0.1", server["port"], timeout=15)
    connection.request("GET", "/_test/raise", headers={"X-Request-ID": rid})
    assert connection.getresponse().status == 500
    connection.close()
    connection = http.client.HTTPConnection("127.0.0.1", server["port"], timeout=15)
    connection.request("GET", "/health")
    assert connection.getresponse().status == 200
    connection.close()
    server["process"].terminate()
    server["process"].join(15)

    lines = [
        line for line in server["log"].read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    records: list[dict[str, Any]] = [json.loads(line) for line in lines]  # every line is JSON

    errors = [r for r in records if "Exception in ASGI application" in str(r.get("event"))]
    assert len(errors) == 1, [r.get("event") for r in records]
    error = errors[0]
    assert error["level"] == "error"
    assert error["request_id"] == rid
    assert error["method"] == "GET"
    assert error["path"] == "/_test/raise"
    assert "route failed on purpose" in error["exception"]  # the traceback is kept, once

    access = [
        r
        for r in records
        if r.get("logger") == "uvicorn.access" and "/health" in str(r.get("event"))
    ]
    assert access, [r.get("event") for r in records]
    assert access[0]["level"] == "info"
    assert sum("route failed on purpose" in line for line in lines) == 1  # written once
