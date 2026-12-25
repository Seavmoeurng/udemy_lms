import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.models.order import OrderStatus

MoneyFloat = Annotated[
    Decimal,
    PlainSerializer(lambda v: float(v), return_type=float, when_used="json"),
]


class CartItemResponse(BaseModel):
    course_id: uuid.UUID
    course_title: str
    original_price: MoneyFloat
    discount_amount: MoneyFloat
    final_price: MoneyFloat
    coupon_code: str | None = None
    instructor_share_pct: MoneyFloat
    thumbnail_url: str | None = None


class CartResponse(BaseModel):
    items: list[CartItemResponse]
    subtotal: MoneyFloat
    discount_total: MoneyFloat
    total: MoneyFloat
    coupon_code: str | None = None
    currency: str = "USD"


class AddCartItemRequest(BaseModel):
    course_id: uuid.UUID


class ValidateCouponRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class CouponValidateResponse(BaseModel):
    valid: bool
    code: str
    discount_pct: int
    is_instructor_referral: bool
    instructor_share_pct: MoneyFloat
    course_id: uuid.UUID | None = None
    cart: CartResponse


class CheckoutRequest(BaseModel):
    coupon_code: str | None = Field(default=None, max_length=64)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    unit_price: MoneyFloat
    coupon_code: str | None = None
    instructor_share_pct: MoneyFloat


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    total_amount: MoneyFloat
    currency: str
    payment_provider_id: str | None = None
    status: OrderStatus
    created_at: datetime
    items: list[OrderItemResponse] = Field(default_factory=list)


class CheckoutResponse(BaseModel):
    order: OrderResponse
    stripe_checkout_url: str | None = None
    mock_checkout_url: str | None = None


class PaymentCompletionResponse(BaseModel):
    order: OrderResponse
    message: str


class WebhookIgnoredResponse(BaseModel):
    message: str


class AdminDashboardResponse(BaseModel):
    gmv: MoneyFloat
    total_paid_orders: int
    total_items_sold: int
    instructor_payout_total: MoneyFloat
    platform_net_revenue: MoneyFloat
    currency: str = "USD"
    recent_orders: list[OrderResponse] = Field(default_factory=list)
