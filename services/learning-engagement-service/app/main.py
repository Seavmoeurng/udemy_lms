from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.events import learning_rabbit
from app.core.exceptions import ProblemException, register_exception_handlers
from app.core.media_client import close_media_channel
from app.core.redis_client import close_redis, ping_redis
from app.db.session import engine, get_db
from app.routers import engagement, learning

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await learning_rabbit.start()
    try:
        yield
    finally:
        await learning_rabbit.stop()
        await close_media_channel()
        await close_redis()
        await engine.dispose()


app = FastAPI(
    title="Learning & Engagement Service",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/enrollments/docs",
    openapi_url="/api/v1/enrollments/openapi.json",
)

register_exception_handlers(app)
app.include_router(learning.router)
app.include_router(engagement.router)


@app.api_route("/health", methods=["GET", "HEAD"], status_code=status.HTTP_200_OK)
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
        redis_ok = await ping_redis()
        if not redis_ok:
            raise RuntimeError("Redis PING returned False")
    except Exception as exc:
        raise ProblemException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Service Unavailable",
            detail=f"Dependency health check failed: {exc}",
        ) from exc

    return {
        "status": "ok",
        "service": settings.service_name,
        "database": "connected",
        "redis": "connected",
        "rabbitmq": "connected" if learning_rabbit.is_connected() else "disconnected",
        "timestamp": datetime.now(UTC).isoformat(),
    }
