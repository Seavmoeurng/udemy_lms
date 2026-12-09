import io
from datetime import timedelta
from urllib.parse import urlparse

from minio import Minio

from app.core.config import get_settings

_internal_client: Minio | None = None
_presign_client: Minio | None = None


def _get_clients() -> tuple[Minio, Minio]:
    global _internal_client, _presign_client
    settings = get_settings()

    if _internal_client is None:
        parsed_internal = urlparse(settings.minio_endpoint)
        host = parsed_internal.netloc or settings.minio_endpoint
        secure = parsed_internal.scheme == "https"
        _internal_client = Minio(
            host,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=secure,
        )

    if _presign_client is None:
        parsed_pub = urlparse(settings.minio_public_endpoint)
        pub_host = parsed_pub.netloc or "localhost:9000"
        pub_secure = parsed_pub.scheme == "https"
        _presign_client = Minio(
            pub_host,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=pub_secure,
            region="us-east-1",
        )

    return _internal_client, _presign_client


def upload_certificate_pdf(verification_code: str, pdf_bytes: bytes) -> str:
    settings = get_settings()
    internal_client, _ = _get_clients()
    bucket = settings.minio_bucket_certificates
    object_name = f"{verification_code}.pdf"

    if not internal_client.bucket_exists(bucket):
        internal_client.make_bucket(bucket)

    internal_client.put_object(
        bucket_name=bucket,
        object_name=object_name,
        data=io.BytesIO(pdf_bytes),
        length=len(pdf_bytes),
        content_type="application/pdf",
    )
    return f"{settings.minio_public_endpoint.rstrip('/')}/{bucket}/{object_name}"


def presign_certificate_download(verification_code: str, ttl_seconds: int = 3600) -> str:
    settings = get_settings()
    _, presign_client = _get_clients()
    object_name = f"{verification_code}.pdf"
    return presign_client.presigned_get_object(
        bucket_name=settings.minio_bucket_certificates,
        object_name=object_name,
        expires=timedelta(seconds=ttl_seconds),
    )
