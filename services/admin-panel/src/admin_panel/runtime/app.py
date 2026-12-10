import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from admin_panel.presentation.api import analytics, auth, broadcast, payments, users
from admin_panel.runtime import probes
from admin_panel.shared import db, observability
from admin_panel.shared.config import ObservabilitySettings
from admin_panel.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Probes and the heartbeat share uvicorn's loop; probes are on loopback only (0008.22).
    settings = ObservabilitySettings()
    runner = await probes.start_probes(settings.probe_port)
    await db.check_live()  # readiness is known before the first request
    heartbeat = asyncio.create_task(
        probes.heartbeat_loop(
            settings.hc_ping_key or None, settings.hc_slug, check_db=db.check_live
        )
    )
    yield
    heartbeat.cancel()
    if runner is not None:
        await runner.cleanup()


observability.configure_logging()
observability.init_sentry(ObservabilitySettings().sentry_dsn)

app = FastAPI(title="TezMath Admin Panel", version="1.0.0", lifespan=lifespan)
app.add_middleware(RequestLogContext)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])
app.include_router(payments.router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(broadcast.router, prefix="/api/v1/broadcast", tags=["broadcast"])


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
