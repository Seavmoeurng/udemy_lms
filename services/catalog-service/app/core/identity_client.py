import uuid
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.redis_client import get_json, set_json

INSTRUCTOR_CACHE_TTL_SECONDS = 300


async def get_instructor_info(instructor_id: uuid.UUID) -> dict[str, Any]:
    cache_key = f"catalog:instructor:{instructor_id}"
    cached = await get_json(cache_key)
    if isinstance(cached, dict):
        return cached

    settings = get_settings()
    url = f"{settings.identity_service_url.rstrip('/')}/api/v1/internal/users/{instructor_id}"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                await set_json(cache_key, data, INSTRUCTOR_CACHE_TTL_SECONDS)
                return data
    except Exception:
        pass

    return {
        "id": str(instructor_id),
        "full_name": "Instructor",
        "headline": None,
        "avatar_url": None,
        "role": "INSTRUCTOR",
    }
