import json
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

CART_TTL_SECONDS = 7 * 24 * 3600

_redis_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.redis_url, encoding="utf-8", decode_responses=True
        )
    return _redis_client


def _cart_key(user_id: str) -> str:
    return f"cart:{user_id}"


async def get_cart(user_id: str) -> dict[str, Any]:
    raw = await get_redis().get(_cart_key(user_id))
    if not raw:
        return {"items": [], "coupon_code": None}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {"items": [], "coupon_code": None}
    data.setdefault("items", [])
    data.setdefault("coupon_code", None)
    return data


async def save_cart(user_id: str, cart_data: dict[str, Any]) -> None:
    await get_redis().set(
        _cart_key(user_id),
        json.dumps(cart_data, default=str),
        ex=CART_TTL_SECONDS,
    )


async def clear_cart(user_id: str) -> None:
    await get_redis().delete(_cart_key(user_id))


async def ping_redis() -> bool:
    return bool(await get_redis().ping())


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
