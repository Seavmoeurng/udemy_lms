import json
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

CATEGORIES_CACHE_KEY = "catalog:categories:tree"
CATEGORIES_TTL_SECONDS = 600
COURSE_LIST_TTL_SECONDS = 120
COURSE_DETAIL_TTL_SECONDS = 120

_redis_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.redis_url, encoding="utf-8", decode_responses=True
        )
    return _redis_client


async def get_json(key: str) -> Any | None:
    try:
        raw = await get_redis().get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        return None


async def set_json(key: str, value: Any, ttl_seconds: int) -> None:
    try:
        await get_redis().set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        pass


async def invalidate_catalog_cache() -> None:
    try:
        client = get_redis()
        keys: list[str] = [CATEGORIES_CACHE_KEY]
        async for key in client.scan_iter(match="catalog:courses:*", count=200):
            keys.append(key)
        async for key in client.scan_iter(match="catalog:course:*", count=200):
            keys.append(key)
        if keys:
            await client.delete(*keys)
    except Exception:
        pass


async def ping_redis() -> bool:
    return bool(await get_redis().ping())


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
