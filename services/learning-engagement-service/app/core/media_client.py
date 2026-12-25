"""gRPC client for media-worker-service (proto/media_service.proto).

The media_service_pb2 modules are generated from the proto when the image is built.
"""

import logging
import time
import uuid

import grpc
import jwt
import media_service_pb2
import media_service_pb2_grpc

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_channel: grpc.aio.Channel | None = None


def _stub() -> media_service_pb2_grpc.MediaServiceStub:
    global _channel
    if _channel is None:
        _channel = grpc.aio.insecure_channel(
            get_settings().media_grpc_addr,
            options=[("grpc.max_reconnect_backoff_ms", 5000)],
        )
    return media_service_pb2_grpc.MediaServiceStub(_channel)


async def close_media_channel() -> None:
    global _channel
    if _channel is not None:
        await _channel.close()
        _channel = None


def _service_metadata() -> tuple[tuple[str, str], ...]:
    """Short-lived token identifying this service, for calls made after our own access check."""
    settings = get_settings()
    token = jwt.encode(
        {"sub": settings.service_name, "type": "service", "exp": int(time.time()) + 60},
        settings.jwt_access_secret,
        algorithm=settings.jwt_algorithm,
    )
    return (("authorization", f"Bearer {token}"),)


async def fetch_signed_stream_url(
    media_id: str,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    lecture_id: uuid.UUID,
) -> str | None:
    """Return a signed playlist URL, or None while the video is not available."""
    request = media_service_pb2.StreamUrlRequest(
        user_id=str(user_id),
        course_id=str(course_id),
        lecture_id=str(lecture_id),
        media_asset_id=media_id,
    )
    try:
        response = await _stub().GetSignedStreamUrl(
            request, metadata=_service_metadata(), timeout=3.0
        )
    except grpc.aio.AioRpcError as exc:
        if exc.code() != grpc.StatusCode.NOT_FOUND:
            logger.warning(
                "GetSignedStreamUrl failed for media %s: %s %s", media_id, exc.code(), exc.details()
            )
        return None
    return response.signed_stream_url or None
