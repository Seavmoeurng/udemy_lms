import asyncio
import json
import logging
import uuid
from typing import Any

import aio_pika
from aio_pika import ExchangeType
from sqlalchemy import update

from app.core.config import get_settings
from app.core.redis_client import invalidate_catalog_cache
from app.db.session import AsyncSessionLocal
from app.models.catalog import Course, Lecture

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "udemy.events"
QUEUE_NAME = "catalog.events"
ROUTING_KEYS = [
    "media.transcoded",
    "MediaTranscoded",
    "review.submitted",
    "ReviewSubmitted",
    "order.paid",
    "OrderPaid",
]


def _extract_event(routing_key: str, raw_payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    event_type = str(raw_payload.get("event_type") or routing_key)
    data = raw_payload.get("data")
    if isinstance(data, dict):
        return event_type, data
    payload = raw_payload.get("payload")
    if isinstance(payload, dict):
        return event_type, payload
    return event_type, raw_payload


async def process_event_payload(routing_key: str, raw_payload: dict[str, Any]) -> None:
    event_type, data = _extract_event(routing_key, raw_payload)
    normalized = event_type.replace(".", "").replace("_", "").lower()

    async with AsyncSessionLocal() as session:
        if normalized == "mediatranscoded":
            media_id = uuid.UUID(str(data["media_id"]))
            hls_url = str(data["hls_url"])
            duration_sec = int(data.get("duration_sec", 0))
            await session.execute(
                update(Lecture)
                .where(Lecture.media_id == media_id)
                .values(video_hls_url=hls_url, duration_sec=duration_sec)
            )
            await session.commit()
            await invalidate_catalog_cache()
            logger.info("Processed MediaTranscoded for media_id=%s", media_id)

        elif normalized == "reviewsubmitted":
            course_id = uuid.UUID(str(data["course_id"]))
            avg_rating = float(data["avg_rating"])
            await session.execute(
                update(Course)
                .where(Course.id == course_id)
                .values(avg_rating=avg_rating)
            )
            await session.commit()
            await invalidate_catalog_cache()
            logger.info("Processed ReviewSubmitted for course_id=%s avg_rating=%s", course_id, avg_rating)

        elif normalized == "orderpaid":
            raw_ids = data.get("course_ids") or []
            course_ids = [uuid.UUID(str(cid)) for cid in raw_ids]
            if course_ids:
                await session.execute(
                    update(Course)
                    .where(Course.id.in_(course_ids))
                    .values(total_students=Course.total_students + 1)
                )
                await session.commit()
                await invalidate_catalog_cache()
                logger.info("Processed OrderPaid for %d course(s)", len(course_ids))


class CatalogEventConsumer:
    def __init__(self) -> None:
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._channel: aio_pika.abc.AbstractChannel | None = None
        self._queue: aio_pika.abc.AbstractQueue | None = None
        self._consumer_tag: str | None = None
        self._retry_task: asyncio.Task[None] | None = None

    def is_connected(self) -> bool:
        return bool(
            self._connection
            and not self._connection.is_closed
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
            exchange = await self._channel.declare_exchange(
                EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
            )
            self._queue = await self._channel.declare_queue(QUEUE_NAME, durable=True)
            for key in ROUTING_KEYS:
                await self._queue.bind(exchange, routing_key=key)

            self._consumer_tag = await self._queue.consume(self._on_message)
            logger.info("Catalog RabbitMQ consumer listening on queue '%s'", QUEUE_NAME)
        except Exception as exc:
            logger.warning("Catalog RabbitMQ consumer start deferred: %s", exc)
            self._connection = None
            self._channel = None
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
            await process_event_payload(message.routing_key or "", raw_payload)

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
        self._queue = None
        self._consumer_tag = None


catalog_consumer = CatalogEventConsumer()
