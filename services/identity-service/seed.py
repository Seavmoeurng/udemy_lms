import asyncio

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal, engine
from app.models.user import User, UserRole

SEED_USERS = [
    {
        "email": "admin@udemy-clone.local",
        "password": "Admin123!",
        "full_name": "Platform Administrator",
        "role": UserRole.ADMIN,
        "headline": "Platform Operations & Trust",
        "bio": "Udemy-clone platform administrator account.",
    },
    {
        "email": "instructor1@udemy-clone.local",
        "password": "Teach123!",
        "full_name": "Dr. Elena Vance",
        "role": UserRole.INSTRUCTOR,
        "headline": "Principal Distributed Systems Architect",
        "bio": "Teaching microservices, Go, Python, and cloud-native architecture.",
    },
    {
        "email": "instructor2@udemy-clone.local",
        "password": "Teach123!",
        "full_name": "Marcus Chen",
        "role": UserRole.INSTRUCTOR,
        "headline": "Full-Stack TypeScript & Next.js Educator",
        "bio": "Building production web applications and design systems.",
    },
    {
        "email": "student1@udemy-clone.local",
        "password": "Learn123!",
        "full_name": "Alex Rivera",
        "role": UserRole.STUDENT,
        "headline": "Aspiring Software Engineer",
        "bio": "Learning full-stack engineering and system design.",
    },
    {
        "email": "student2@udemy-clone.local",
        "password": "Learn123!",
        "full_name": "Priya Nair",
        "role": UserRole.STUDENT,
        "headline": "Backend Developer",
        "bio": "Focusing on cloud infrastructure and streaming media.",
    },
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        user_count = await session.scalar(select(func.count()).select_from(User))
        if user_count and user_count > 0:
            print(f"[seed] Database already contains {user_count} users; skipping seed.")
            return

        for item in SEED_USERS:
            session.add(
                User(
                    email=item["email"],
                    password_hash=hash_password(item["password"]),
                    full_name=item["full_name"],
                    role=item["role"],
                    headline=item["headline"],
                    bio=item["bio"],
                )
            )
        await session.commit()
        print(f"[seed] Seeded {len(SEED_USERS)} default users into identity_db.")


async def main() -> None:
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
