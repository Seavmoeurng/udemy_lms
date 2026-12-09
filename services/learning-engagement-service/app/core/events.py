import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.models.learning import Enrollment

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "udemy.events"
QUEUE_NAME = "learning.events"
ROUTING_KEYS = ["order.paid", "OrderPaid"]


def _extract_event(routing_key: str, raw_payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    event_type = str(raw_payload.get("event_type") or routing_key)
    data = raw_payload.get("data")
    if isinstance(data, dict):
        return event_type, data
    return event_type, raw_payload


async def process_order_paid_payload(routing_key: str, raw_payload: dict[str, Any]) -> None:
    event_type, data = _extract_event(routing_key, raw_payload)
    normalized = event_type.replace(".", "").replace("_", "").lower()
    if normalized != "orderpaid":
        return

    raw_user_id = data.get("user_id") or raw_payload.get("user_id")
    raw_course_ids = data.get("course_ids") or raw_payload.get("course_ids") or []
    if not raw_user_id or not raw_course_ids:
        return

    user_id = uuid.UUID(str(raw_user_id))
    course_ids = [uuid.UUID(str(cid)) for cid in raw_course_ids]

    async with AsyncSessionLocal() as session:
        for cid in course_ids:
            stmt = (
                pg_insert(Enrollment)
                .values(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    course_id=cid,
                    progress_pct=0.0,
                )
                .on_conflict_do_nothing(index_elements=["user_id", "course_id"])
            )
            await session.execute(stmt)
        await session.commit()
    logger.info("Idempotently enrolled user=%s in %d course(s)", user_id, len(course_ids))


class LearningRabbitManager:
    def __init__(self) -> None:
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._channel: aio_pika.abc.AbstractChannel | None = None
        self._exchange: aio_pika.abc.AbstractExchange | None = None
        self._queue: aio_pika.abc.AbstractQueue | None = None
        self._consumer_tag: str | None = None
        self._retry_task: asyncio.Task[None] | None = None

    def is_connected(self) -> bool:
        return bool(
            self._connection
            and not self._connection.is_closed
            and self._exchange is not None
            and self._queue is not None
        )

    async def start(self) -> None:
        settings = get_settings()
        if not settings.rabbitmq_url:
            return
        try:
            self._connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            self._channel = await self._connection.channel()
            await self._channel.set_qos(prefetch_count=20)
            self._exchange = await self._channel.declare_exchange(
                EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
            )
            self._queue = await self._channel.declare_queue(QUEUE_NAME, durable=True)
            for key in ROUTING_KEYS:
                await self._queue.bind(self._exchange, routing_key=key)

            self._consumer_tag = await self._queue.consume(self._on_message)
            logger.info("Learning RabbitMQ consumer listening on queue '%s'", QUEUE_NAME)
        except Exception as exc:
            logger.warning("Learning RabbitMQ start deferred: %s", exc)
            self._connection = None
            self._channel = None
            self._exchange = None
            self._queue = None
            if self._retry_task is None or self._retry_task.done():
                self._retry_task = asyncio.create_task(self._retry_loop())

    async def _retry_loop(self) -> None:
        while not self.is_connected():
            await asyncio.sleep(5)
            try:
                await self.start()
            except Exception:
                pass

    async def _on_message(self, message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            raw_payload = json.loads(message.body.decode("utf-8"))
            await process_order_paid_payload(message.routing_key or "", raw_payload)

    async def publish_review_submitted(self, *, course_id: str, avg_rating: float) -> None:
        if self._exchange is None:
            await self.start()
        if self._exchange is None:
            logger.warning("Skipping ReviewSubmitted publish; RabbitMQ unavailable")
            return

        payload = {
            "event_type": "ReviewSubmitted",
            "occurred_at": datetime.now(UTC).isoformat(),
            "course_id": course_id,
            "avg_rating": avg_rating,
            "data": {
                "course_id": course_id,
                "avg_rating": avg_rating,
            },
        }
        message = Message(
            body=json.dumps(payload).encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
        )
        await self._exchange.publish(message, routing_key="review.submitted")

    async def stop(self) -> None:
        if self._retry_task and not self._retry_task.done():
            self._retry_task.cancel()
        if self._queue and self._consumer_tag:
            try:
                await self._queue.cancel(self._consumer_tag)
            except Exception:
                pass
        if self._connection and not self._connection.is_closed:
            await self._connection.close()
        self._connection = None
        self._channel = None
        self._exchange = None
        self._queue = None
        self._consumer_tag = None


learning_rabbit = LearningRabbitManager()
