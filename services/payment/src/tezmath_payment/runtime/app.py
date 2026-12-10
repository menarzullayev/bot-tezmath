import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from tezmath_payment.presentation.api import click, orders, payme, webhooks
from tezmath_payment.runtime import probes
from tezmath_payment.shared import db, observability
from tezmath_payment.shared.config import get_settings
from tezmath_payment.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Probes and the heartbeat share uvicorn's loop; probes are on loopback only (0008.22).
    settings = get_settings()
    runner = await probes.start_probes(settings.probe_port)
    heartbeat = asyncio.create_task(
        probes.heartbeat_loop(
            settings.hc_ping_key or None, settings.hc_slug, check_db=db.check_live
        )
    )
    yield
    await probes.stop_heartbeat(heartbeat)
    if runner is not None:
        await runner.cleanup()


observability.configure_logging()
observability.route_uvicorn_logs_through_root()
_settings = get_settings()
observability.init_sentry(
    _settings.sentry_dsn,
    secrets=(
        _settings.database_url,
        _settings.redis_url,
        _settings.payme_secret_key,
        _settings.click_secret_key,
        _settings.internal_api_key,
    ),
)

app = FastAPI(title="TezMath Payment Service", version="1.0.0", lifespan=lifespan)

app.include_router(orders.router, prefix="/api/v1/orders", tags=["orders"])
app.include_router(payme.router, prefix="/api/v1/payme", tags=["payme"])
app.include_router(click.router, prefix="/api/v1/click", tags=["click"])
app.include_router(webhooks.router, prefix="/api/v1/webhooks", tags=["webhooks"])


@app.middleware("http")
async def count_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    route = request.scope.get("route")
    template = getattr(route, "path", "unmatched")  # low cardinality: route template, not URL
    observability.HTTP_REQUESTS.labels(
        route=template, status=f"{response.status_code // 100}xx"
    ).inc()
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# Outermost on purpose: the context must be bound in the task the server logs errors from;
# a BaseHTTPMiddleware below runs the route in another task.
app.add_middleware(RequestLogContext)
