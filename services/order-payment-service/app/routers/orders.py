import json
import uuid
from decimal import Decimal

import stripe
from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser, get_current_user, require_student
from app.core.catalog_client import fetch_course
from app.core.config import get_settings
from app.core.events import order_event_publisher
from app.core.exceptions import ProblemException
from app.core.pricing import compute_cart_pricing, resolve_coupon
from app.core.redis_client import clear_cart, get_cart
from app.db.session import get_db
from app.models.order import Order, OrderItem, OrderStatus
from app.schemas.order import (
    CheckoutRequest,
    CheckoutResponse,
    OrderResponse,
    PaymentCompletionResponse,
    WebhookIgnoredResponse,
)

# Other Stripe events (expired sessions, failed payments, ...) must never pay an order.
PAID_EVENT_TYPES = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}
PAID_PAYMENT_STATUSES = {"paid", "no_payment_required"}

router = APIRouter(prefix="/api/v1", tags=["Orders & Payments"])


def _can_mock_pay(order: Order) -> bool:
    """Free orders never reach Stripe, so they complete this way in every mode."""
    return get_settings().mock_payments_enabled or order.total_amount <= Decimal("0.00")


async def _load_order(db: AsyncSession, order_id: uuid.UUID) -> Order | None:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _finalize_order_paid(
    db: AsyncSession,
    order: Order,
    provider_id: str | None,
) -> tuple[Order, bool]:
    if order.status == OrderStatus.PAID:
        return order, False

    if order.status != OrderStatus.PEND:
        raise ProblemException(
            status_code=status.HTTP_409_CONFLICT,
            title="Conflict",
            detail=f"Order {order.id} cannot transition from {order.status.value} to PAID.",
        )

    order.status = OrderStatus.PAID
    if provider_id:
        order.payment_provider_id = provider_id
    db.add(order)
    await db.commit()

    refreshed = await _load_order(db, order.id)
    assert refreshed is not None

    await clear_cart(str(refreshed.user_id))
    await order_event_publisher.publish_order_paid(
        order_id=str(refreshed.id),
        user_id=str(refreshed.user_id),
        course_ids=[str(item.course_id) for item in refreshed.items],
        total_amount=float(refreshed.total_amount),
        currency=refreshed.currency,
    )
    return refreshed, True


def _create_stripe_session(
    *,
    secret_key: str,
    order_id: str,
    user_id: str,
    frontend_url: str,
    items: list[OrderItem],
    currency: str,
) -> tuple[str, str]:
    stripe.api_key = secret_key
    line_items = [
        {
            "price_data": {
                "currency": currency.lower(),
                "product_data": {"name": item.course_title},
                "unit_amount": int((item.unit_price * Decimal("100")).to_integral_value()),
            },
            "quantity": 1,
        }
        for item in items
    ]
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=line_items,
        client_reference_id=order_id,
        metadata={"order_id": order_id, "user_id": user_id},
        success_url=f"{frontend_url.rstrip('/')}/checkout/success?order_id={order_id}",
        cancel_url=f"{frontend_url.rstrip('/')}/cart",
    )
    return str(session.id), str(session.url)


@router.post("/orders/checkout", response_model=CheckoutResponse, status_code=status.HTTP_201_CREATED)
async def checkout(
    payload: CheckoutRequest | None = None,
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> CheckoutResponse:
    user_id_str = str(current_user.id)
    cart_data = await get_cart(user_id_str)
    raw_items = cart_data.get("items") or []
    if not raw_items:
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Cannot checkout with an empty cart.",
        )

    # Re-fetch authoritative course pricing and publication state from catalog-service.
    verified_items: list[dict] = []
    for entry in raw_items:
        cid = uuid.UUID(str(entry["course_id"]))
        course = await fetch_course(cid)
        if course.get("status") != "PUB":
            raise ProblemException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                title="Unprocessable Entity",
                detail=f"Course '{course.get('title', cid)}' is no longer published.",
            )
        verified_items.append(
            {
                "course_id": str(course["id"]),
                "course_title": str(course["title"]),
                "unit_price": str(course["price"]),
                "thumbnail_url": course.get("thumbnail_url"),
            }
        )

    coupon = None
    requested_code = payload.coupon_code if (payload and payload.coupon_code) else None
    if requested_code:
        coupon = await resolve_coupon(db, requested_code, strict=True)
    elif cart_data.get("coupon_code"):
        coupon = await resolve_coupon(db, str(cart_data["coupon_code"]), strict=False)

    computed = compute_cart_pricing(verified_items, coupon)

    order = Order(
        user_id=current_user.id,
        total_amount=computed.total,
        currency=computed.currency,
        status=OrderStatus.PEND,
    )
    db.add(order)
    await db.flush()

    created_items: list[OrderItem] = []
    for item in computed.items:
        order_item = OrderItem(
            order_id=order.id,
            course_id=uuid.UUID(item.course_id),
            course_title=item.course_title,
            unit_price=item.final_price,
            coupon_code=item.coupon_code,
            instructor_share_pct=item.instructor_share_pct,
        )
        db.add(order_item)
        created_items.append(order_item)

    settings = get_settings()
    stripe_checkout_url: str | None = None
    if settings.has_live_stripe_key and computed.total > Decimal("0.00"):
        try:
            session_id, session_url = await run_in_threadpool(
                _create_stripe_session,
                secret_key=settings.stripe_secret_key,
                order_id=str(order.id),
                user_id=user_id_str,
                frontend_url=settings.frontend_url,
                items=created_items,
                currency=computed.currency,
            )
            order.payment_provider_id = session_id
            stripe_checkout_url = session_url
        except Exception:
            stripe_checkout_url = None

    await db.commit()
    loaded = await _load_order(db, order.id)
    assert loaded is not None

    return CheckoutResponse(
        order=OrderResponse.model_validate(loaded),
        stripe_checkout_url=stripe_checkout_url,
        mock_checkout_url=(
            f"/api/v1/orders/{loaded.id}/mock-pay" if _can_mock_pay(loaded) else None
        ),
    )


@router.post("/orders/{order_id}/mock-pay", response_model=PaymentCompletionResponse)
async def mock_pay_order(
    order_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentCompletionResponse:
    order = await _load_order(db, order_id)
    if order is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Order {order_id} was not found.",
        )

    if order.user_id != current_user.id and current_user.role != "ADMIN":
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You do not own this order.",
        )

    if not _can_mock_pay(order):
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="Sandbox payments are disabled. Please pay through Stripe.",
        )

    paid_order, transitioned = await _finalize_order_paid(
        db, order, provider_id=order.payment_provider_id or f"mock_pi_{order.id}"
    )
    msg = "Payment completed in sandbox mode." if transitioned else "Order was already paid."
    return PaymentCompletionResponse(
        order=OrderResponse.model_validate(paid_order),
        message=msg,
    )


@router.post(
    "/webhooks/payment",
    response_model=PaymentCompletionResponse | WebhookIgnoredResponse,
)
async def payment_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> PaymentCompletionResponse | WebhookIgnoredResponse:
    """Accept Stripe-signed events only, in every mode. Sandbox payments use /mock-pay."""
    settings = get_settings()
    sig_header = request.headers.get("Stripe-Signature")
    if not sig_header:
        raise ProblemException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Unauthorized",
            detail="Missing Stripe-Signature header.",
        )
    # The placeholder secret is public in the repository, so anyone could sign with it.
    if not settings.has_live_webhook_secret:
        raise ProblemException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Service Unavailable",
            detail="STRIPE_WEBHOOK_SECRET is not configured, so webhooks cannot be verified.",
        )

    raw_body = await request.body()
    try:
        stripe.Webhook.construct_event(
            payload=raw_body,
            sig_header=sig_header,
            secret=settings.stripe_webhook_secret.strip(),
        )
        payload = json.loads(raw_body)
    except Exception as exc:
        raise ProblemException(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Bad Request",
            detail="Invalid Stripe webhook signature or payload.",
        ) from exc

    data_obj = payload.get("data", {}).get("object", {}) if isinstance(payload.get("data"), dict) else {}
    if (
        payload.get("type") not in PAID_EVENT_TYPES
        or data_obj.get("payment_status") not in PAID_PAYMENT_STATUSES
    ):
        return WebhookIgnoredResponse(message="Event ignored: it does not confirm a payment.")

    metadata = data_obj.get("metadata", {}) if isinstance(data_obj.get("metadata"), dict) else {}

    raw_order_id = metadata.get("order_id") or data_obj.get("client_reference_id")
    if not raw_order_id:
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Webhook payload must include order_id.",
        )

    try:
        order_id = uuid.UUID(str(raw_order_id))
    except ValueError as exc:
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="order_id must be a valid UUID.",
        ) from exc

    order = await _load_order(db, order_id)
    if order is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Order {order_id} was not found.",
        )

    provider_id = (
        data_obj.get("payment_intent")
        or data_obj.get("id")
        or f"webhook_{order.id}"
    )

    paid_order, transitioned = await _finalize_order_paid(db, order, provider_id=str(provider_id))
    msg = "Payment webhook processed." if transitioned else "Order was already paid."
    return PaymentCompletionResponse(
        order=OrderResponse.model_validate(paid_order),
        message=msg,
    )


@router.get("/orders", response_model=list[OrderResponse])
async def list_my_orders(
    current_user: CurrentUser = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> list[OrderResponse]:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
    )
    orders = list((await db.execute(stmt)).scalars().all())
    return [OrderResponse.model_validate(o) for o in orders]
