from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from redis import Redis

from mediflow.core.config import Settings, get_settings
from mediflow.core.db import create_db_engine
from mediflow.core.exception_handlers import register_exception_handlers
from mediflow.core.health import check_mysql, check_redis
from mediflow.core.logging import configure_logging
from mediflow.core.request_id import RequestContextMiddleware
from mediflow.modules.identity.passwords import HibpBreachChecker
from mediflow.modules.identity.router import InviteNoStoreMiddleware
from mediflow.modules.identity.router import router as identity_router


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(resolved_settings)
        redis_client: Redis = Redis.from_url(
            resolved_settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        app.state.settings = resolved_settings
        app.state.db_engine = engine
        app.state.redis = redis_client
        app.state.breach_checker = HibpBreachChecker()
        try:
            yield
        finally:
            redis_client.close()
            engine.dispose()

    app = FastAPI(title=resolved_settings.app_name, lifespan=lifespan)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(InviteNoStoreMiddleware)
    register_exception_handlers(app)
    app.include_router(identity_router, prefix="/api/v1")

    @app.get("/api/v1/health")
    def health() -> JSONResponse:
        mysql = check_mysql(app.state.db_engine)
        redis_status = check_redis(app.state.redis)
        ok = mysql.ok and redis_status.ok
        payload: dict[str, Any] = {
            "status": "ok" if ok else "degraded",
            "mysql": "ok" if mysql.ok else "unavailable",
            "redis": "ok" if redis_status.ok else "unavailable",
        }
        return JSONResponse(status_code=200 if ok else 503, content=payload)

    return app
