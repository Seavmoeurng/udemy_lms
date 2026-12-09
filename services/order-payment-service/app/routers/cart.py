import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser, require_student
from app.core.catalog_client import fetch_course
from app.core.exceptions import ProblemException
from app.core.pricing import (
    ORGANIC_SHARE_PCT,
    REFERRAL_SHARE_PCT,
    compute_cart_pricing,
    resolve_coupon,
)
from app.core.redis_client import get_cart, save_cart
from app.db.session import get_db
from app.schemas.order import (
    AddCartItemRequest,
    CartItemResponse,
    CartResponse,
    CouponValidateResponse,
    ValidateCouponRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Cart & Coupons"])


def _to_cart_response(computed) -> CartResponse:
    return CartResponse(
        items=[
            CartItemResponse(
                course_id=uuid.UUID(item.course_id),
                course_title=item.course_title,
                original_price=item.original_price,
                discount_amount=item.discount_amount,
                final_price=item.final_price,
                coupon_code=item.coupon_code,
                instructor_share_pct=item.instructor_share_pct,
                thumbnail_url=item.thumbnail_url,
            )
            for item in computed.items
        ],
        subtotal=computed.subtotal,
        discount_total=computed.discount_total,
        total=computed.total,
        coupon_code=computed.coupon_code,
        currency=computed.currency,
    )


@router.get("/cart", response_model=CartResponse)
async def get_active_cart(
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    cart_data = await get_cart(str(current_user.id))
    coupon = None
    if cart_data.get("coupon_code"):
        coupon = await resolve_coupon(db, str(cart_data["coupon_code"]), strict=False)
        if coupon is None:
            cart_data["coupon_code"] = None
            await save_cart(str(current_user.id), cart_data)

    computed = compute_cart_pricing(cart_data["items"], coupon)
    return _to_cart_response(computed)


@router.post("/cart/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_cart_item(
    payload: AddCartItemRequest,
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    course = await fetch_course(payload.course_id)
    if course.get("status") != "PUB":
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Only published courses can be added to the shopping cart.",
        )

    user_id = str(current_user.id)
    cart_data = await get_cart(user_id)
    items: list[dict] = cart_data["items"]

    course_id_str = str(course["id"])
    new_entry = {
        "course_id": course_id_str,
        "course_title": str(course["title"]),
        "unit_price": str(course["price"]),
        "thumbnail_url": course.get("thumbnail_url"),
    }

    updated = False
    for idx, existing in enumerate(items):
        if str(existing.get("course_id")) == course_id_str:
            items[idx] = new_entry
            updated = True
            break
    if not updated:
        items.append(new_entry)

    cart_data["items"] = items
    await save_cart(user_id, cart_data)

    coupon = None
    if cart_data.get("coupon_code"):
        coupon = await resolve_coupon(db, str(cart_data["coupon_code"]), strict=False)
    computed = compute_cart_pricing(items, coupon)
    return _to_cart_response(computed)


@router.delete("/cart/items/{course_id}", response_model=CartResponse)
async def remove_cart_item(
    course_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    user_id = str(current_user.id)
    cart_data = await get_cart(user_id)
    cid_str = str(course_id)
    filtered = [item for item in cart_data["items"] if str(item.get("course_id")) != cid_str]
    cart_data["items"] = filtered
    if not filtered:
        cart_data["coupon_code"] = None
    await save_cart(user_id, cart_data)

    coupon = None
    if cart_data.get("coupon_code"):
        coupon = await resolve_coupon(db, str(cart_data["coupon_code"]), strict=False)
    computed = compute_cart_pricing(filtered, coupon)
    return _to_cart_response(computed)


@router.post("/coupons/validate", response_model=CouponValidateResponse)
async def validate_coupon(
    payload: ValidateCouponRequest,
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> CouponValidateResponse:
    coupon = await resolve_coupon(db, payload.code, strict=True)
    assert coupon is not None

    user_id = str(current_user.id)
    cart_data = await get_cart(user_id)
    items: list[dict] = cart_data["items"]
    if not items:
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Add at least one course to your cart before applying a coupon.",
        )

    if coupon.course_id is not None and not any(
        str(item.get("course_id")) == str(coupon.course_id) for item in items
    ):
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail=f"Coupon '{coupon.code}' is not applicable to any course in your cart.",
        )

    cart_data["coupon_code"] = coupon.code
    await save_cart(user_id, cart_data)

    computed = compute_cart_pricing(items, coupon)
    share_pct = REFERRAL_SHARE_PCT if coupon.is_instructor_referral else ORGANIC_SHARE_PCT
    return CouponValidateResponse(
        valid=True,
        code=coupon.code,
        discount_pct=coupon.discount_pct,
        is_instructor_referral=coupon.is_instructor_referral,
        instructor_share_pct=share_pct,
        course_id=coupon.course_id,
        cart=_to_cart_response(computed),
    )
