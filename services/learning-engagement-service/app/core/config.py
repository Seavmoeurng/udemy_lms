from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "learning-engagement-service"
    port: int = 8004
    database_url: str = "postgresql://udemy_admin:udemy_secret_pass@postgres:5432/learning_db"
    redis_url: str = "redis://:redis_secret_pass@redis:6379/3"
    rabbitmq_url: str = "amqp://udemy_mq:udemy_mq_pass@rabbitmq:5672/"
    catalog_service_url: str = "http://catalog-service:8002"
    identity_service_url: str = "http://identity-service:8001"
    media_http_url: str = "http://media-worker-service:8006"
    media_grpc_addr: str = "media-worker-service:8005"
    minio_endpoint: str = "http://minio:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket_certificates: str = "certificates"
    jwt_access_secret: str = "dev_jwt_access_secret_change_in_prod_32chars"
    jwt_algorithm: str = "HS256"

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql+asyncpg://"):
            return url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
