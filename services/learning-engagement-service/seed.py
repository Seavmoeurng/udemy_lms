import asyncio
import uuid

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal, engine
from app.models.learning import Quiz


def build_default_questions(lecture_title: str) -> list[dict]:
    return [
        {
            "id": "q1",
            "question": f"Which practice is recommended in '{lecture_title}'?",
            "options": [
                "Use clear boundaries, validation, and automated verification",
                "Store secrets directly in source code",
                "Bypass healthchecks and timeouts",
            ],
            "correct_index": 0,
        },
        {
            "id": "q2",
            "question": "Why should distributed services avoid cross-database foreign keys?",
            "options": [
                "To prevent JSON serialization",
                "To preserve database-per-service isolation and independent scaling",
                "Because PostgreSQL does not support UUIDs",
            ],
            "correct_index": 1,
        },
        {
            "id": "q3",
            "question": "What HTTP format should microservices return for API error responses?",
            "options": [
                "Plain HTML stack traces",
                "CSV error rows",
                "RFC 7807 Problem Details JSON",
            ],
            "correct_index": 2,
        },
    ]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        existing_count = await session.scalar(select(func.count()).select_from(Quiz))
        if existing_count and existing_count > 0:
            print(f"[seed] learning_db already contains {existing_count} quizzes; skipping seed.")
            return

        settings = get_settings()
        base = settings.catalog_service_url.rstrip("/")
        seeded = 0

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{base}/api/v1/courses?limit=100")
                if resp.status_code != 200:
                    print("[seed] Could not fetch courses from catalog-service; skipping quiz seed.")
                    return
                items = resp.json().get("items", [])

                for item in items:
                    cid = item["id"]
                    detail_resp = await client.get(f"{base}/api/v1/internal/courses/{cid}")
                    if detail_resp.status_code != 200:
                        continue
                    course = detail_resp.json()
                    for sec in course.get("sections", []):
                        for lec in sec.get("lectures", []):
                            if lec.get("content_type") == "QUIZ":
                                lid = uuid.UUID(str(lec["id"]))
                                session.add(
                                    Quiz(
                                        lecture_id=lid,
                                        questions_payload=build_default_questions(str(lec.get("title", "Quiz"))),
                                        passing_score=70,
                                    )
                                )
                                seeded += 1
        except Exception as exc:
            print(f"[seed] Quiz seeding deferred ({exc})")
            return

        if seeded > 0:
            await session.commit()
        print(f"[seed] Seeded {seeded} default quizzes into learning_db.")


async def main() -> None:
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
