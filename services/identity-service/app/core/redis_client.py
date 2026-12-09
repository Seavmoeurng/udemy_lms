import redis.asyncio as aioredis

from app.core.config import get_settings

_redis_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.redis_url, encoding="utf-8", decode_responses=True
        )
    return _redis_client


def _refresh_key(jti: str) -> str:
    return f"refresh_token:{jti}"


async def store_refresh_token(jti: str, user_id: str, ttl_seconds: int) -> None:
    client = get_redis()
    await client.set(_refresh_key(jti), user_id, ex=ttl_seconds)


async def consume_refresh_token(jti: str) -> str | None:
    """Atomically fetch and delete the refresh token JTI to prevent replay attacks."""
    client = get_redis()
    return await client.getdel(_refresh_key(jti))


async def revoke_refresh_token(jti: str) -> int:
    client = get_redis()
    return await client.delete(_refresh_key(jti))


async def ping_redis() -> bool:
    client = get_redis()
    return bool(await client.ping())


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
