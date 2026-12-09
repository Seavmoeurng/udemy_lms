import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.db.session import AsyncSessionLocal, engine
from app.models.order import Coupon


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        existing_count = await session.scalar(select(func.count()).select_from(Coupon))
        if existing_count and existing_count > 0:
            print(f"[seed] order_db already contains {existing_count} coupons; skipping seed.")
            return

        expires_at = datetime.now(UTC) + timedelta(days=365)
        coupons = [
            Coupon(
                code="WELCOME50",
                discount_pct=50,
                is_instructor_referral=False,
                course_id=None,
                expires_at=expires_at,
            ),
            Coupon(
                code="INSTRUCTOR97",
                discount_pct=30,
                is_instructor_referral=True,
                course_id=None,
                expires_at=expires_at,
            ),
        ]
        session.add_all(coupons)
        await session.commit()
        print("[seed] Seeded 2 default coupons (WELCOME50, INSTRUCTOR97) into order_db.")


async def main() -> None:
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
