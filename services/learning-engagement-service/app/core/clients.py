import uuid
from typing import Any

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import ProblemException


async def fetch_course(course_id: uuid.UUID) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.catalog_service_url.rstrip('/')}/api/v1/internal/courses/{course_id}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise ProblemException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Service Unavailable",
            detail=f"Catalog service is temporarily unreachable: {exc}",
        ) from exc

    if resp.status_code == 404:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Course {course_id} was not found in catalog.",
        )
    if resp.status_code != 200:
        raise ProblemException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            title="Bad Gateway",
            detail=f"Catalog service returned unexpected status {resp.status_code}.",
        )
    return resp.json()


async def fetch_lecture_instructor_id(lecture_id: uuid.UUID) -> uuid.UUID:
    settings = get_settings()
    url = f"{settings.catalog_service_url.rstrip('/')}/api/v1/internal/lectures/{lecture_id}/owner"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise ProblemException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Service Unavailable",
            detail="Catalog service is temporarily unreachable.",
        ) from exc

    if resp.status_code == 404:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Lecture {lecture_id} was not found in catalog.",
        )
    if resp.status_code != 200:
        raise ProblemException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            title="Bad Gateway",
            detail=f"Catalog service returned unexpected status {resp.status_code}.",
        )
    return uuid.UUID(str(resp.json()["instructor_id"]))


async def fetch_user(user_id: uuid.UUID) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.identity_service_url.rstrip('/')}/api/v1/internal/users/{user_id}"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return {
        "id": str(user_id),
        "full_name": "Student",
        "headline": None,
        "avatar_url": None,
        "role": "STUDENT",
    }
