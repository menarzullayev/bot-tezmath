"""Loopback-only probe server for /health, /ready and /metrics (0008.22).

Runs in the uvicorn event loop, bound to 127.0.0.1, so the public API never exposes them.
"""

from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from tezmath_renderer.shared import observability
from tezmath_renderer.shared.context_aiohttp import aiohttp_log_context


async def _health(_: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def _ready(_: web.Request) -> web.Response:
    if observability.is_ready():
        return web.json_response({"status": "ready"})
    return web.json_response({"status": "not ready"}, status=503)


async def _metrics(_: web.Request) -> web.Response:
    return web.Response(
        body=generate_latest(observability.registry),
        content_type=CONTENT_TYPE_LATEST.split(";")[0],
    )


def build_app() -> web.Application:
    app = web.Application(middlewares=[aiohttp_log_context])
    app.router.add_get("/health", _health)
    app.router.add_get("/ready", _ready)
    app.router.add_get("/metrics", _metrics)
    return app


async def serve(port: int) -> web.AppRunner:
    runner = web.AppRunner(build_app())
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner
