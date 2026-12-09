from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "catalog-service"
    port: int = 8002
    database_url: str = "postgresql://udemy_admin:udemy_secret_pass@postgres:5432/catalog_db"
    redis_url: str = "redis://:redis_secret_pass@redis:6379/1"
    rabbitmq_url: str = "amqp://udemy_mq:udemy_mq_pass@rabbitmq:5672/"
    jwt_access_secret: str = "dev_jwt_access_secret_change_in_prod_32chars"
    jwt_algorithm: str = "HS256"
    identity_service_url: str = "http://identity-service:8001"
    media_grpc_addr: str = "media-worker-service:8005"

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
