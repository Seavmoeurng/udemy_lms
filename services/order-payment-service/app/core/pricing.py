from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ProblemException
from app.models.order import Coupon

ORGANIC_SHARE_PCT = Decimal("37.00")
REFERRAL_SHARE_PCT = Decimal("97.00")
TWO_PLACES = Decimal("0.01")


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class ComputedCartItem:
    course_id: str
    course_title: str
    original_price: Decimal
    discount_amount: Decimal
    final_price: Decimal
    coupon_code: str | None
    instructor_share_pct: Decimal
    thumbnail_url: str | None = None


@dataclass
class ComputedCart:
    items: list[ComputedCartItem]
    subtotal: Decimal
    discount_total: Decimal
    total: Decimal
    coupon_code: str | None
    currency: str = "USD"


async def resolve_coupon(
    db: AsyncSession,
    code: str,
    *,
    strict: bool = True,
) -> Coupon | None:
    normalized = code.strip().upper()
    if not normalized:
        return None
    coupon = (
        await db.execute(select(Coupon).where(Coupon.code == normalized))
    ).scalar_one_or_none()
    if coupon is None:
        if strict:
            raise ProblemException(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Not Found",
                detail=f"Coupon '{normalized}' does not exist.",
            )
        return None

    now = datetime.now(UTC)
    expires = coupon.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= now:
        if strict:
            raise ProblemException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                title="Unprocessable Entity",
                detail=f"Coupon '{normalized}' has expired.",
            )
        return None

    return coupon


def compute_cart_pricing(
    raw_items: list[dict[str, Any]],
    coupon: Coupon | None,
) -> ComputedCart:
    computed_items: list[ComputedCartItem] = []
    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    total = Decimal("0.00")
    coupon_applied_any = False

    for raw in raw_items:
        cid = str(raw["course_id"])
        title = str(raw["course_title"])
        original_price = quantize_money(Decimal(str(raw["unit_price"])))
        thumb = raw.get("thumbnail_url")

        applies = False
        if coupon is not None:
            if coupon.course_id is None or str(coupon.course_id) == cid:
                applies = True

        if applies and coupon is not None:
            discount = quantize_money(
                original_price * Decimal(coupon.discount_pct) / Decimal("100")
            )
            final_price = quantize_money(max(Decimal("0.00"), original_price - discount))
            share_pct = REFERRAL_SHARE_PCT if coupon.is_instructor_referral else ORGANIC_SHARE_PCT
            applied_code: str | None = coupon.code
            coupon_applied_any = True
        else:
            discount = Decimal("0.00")
            final_price = original_price
            share_pct = ORGANIC_SHARE_PCT
            applied_code = None

        subtotal += original_price
        discount_total += discount
        total += final_price

        computed_items.append(
            ComputedCartItem(
                course_id=cid,
                course_title=title,
                original_price=original_price,
                discount_amount=discount,
                final_price=final_price,
                coupon_code=applied_code,
                instructor_share_pct=share_pct,
                thumbnail_url=thumb,
            )
        )

    return ComputedCart(
        items=computed_items,
        subtotal=quantize_money(subtotal),
        discount_total=quantize_money(discount_total),
        total=quantize_money(total),
        coupon_code=coupon.code if (coupon is not None and coupon_applied_any) else None,
        currency="USD",
    )
