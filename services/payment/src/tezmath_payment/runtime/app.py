from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from tezmath_payment.presentation.api import click, orders, payme, webhooks
from tezmath_payment.runtime import probes
from tezmath_payment.shared import observability
from tezmath_payment.shared.config import get_settings
from tezmath_payment.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Probes live on the same event loop as uvicorn, on loopback only (0008.22).
    runner = await probes.serve(get_settings().probe_port)
    yield
    await runner.cleanup()


observability.configure_logging()
observability.init_sentry(get_settings().sentry_dsn)

app = FastAPI(title="TezMath Payment Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(RequestLogContext)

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
