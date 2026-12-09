from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.events import order_event_publisher
from app.core.exceptions import ProblemException, register_exception_handlers
from app.core.redis_client import close_redis, ping_redis
from app.db.session import engine, get_db
from app.routers import admin, cart, orders

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await order_event_publisher.connect()
    try:
        yield
    finally:
        await order_event_publisher.close()
        await close_redis()
        await engine.dispose()


app = FastAPI(
    title="Order & Payment Service",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/orders/docs",
    openapi_url="/api/v1/orders/openapi.json",
)

register_exception_handlers(app)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(admin.router)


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
        "rabbitmq": "connected" if order_event_publisher.is_connected() else "disconnected",
        "timestamp": datetime.now(UTC).isoformat(),
    }
