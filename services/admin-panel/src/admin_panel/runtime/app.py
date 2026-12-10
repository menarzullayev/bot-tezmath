import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from admin_panel.presentation.api import analytics, auth, broadcast, payments, users
from admin_panel.runtime import probes
from admin_panel.shared import db, observability
from admin_panel.shared.config import (
    ObservabilitySettings,
    get_auth_settings,
    get_broadcast_settings,
    get_db_settings,
)
from admin_panel.shared.context_asgi import RequestLogContext


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Sentry is set up here, not at import: the secrets are read when the service starts, so a
    # setting read at import cannot be cached before the environment is final.
    observability.init_sentry(
        ObservabilitySettings().sentry_dsn,
        secrets=(
            get_db_settings().database_url,
            get_broadcast_settings().rabbitmq_url,
            get_auth_settings().jwt_secret,
            get_auth_settings().admin_secret,
        ),
    )
    # Probes and the heartbeat share uvicorn's loop; probes are on loopback only (0008.22).
    settings = ObservabilitySettings()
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
