from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_ttl_seconds(value: str | int, default: int) -> int:
    """Convert duration strings like '15m', '7d', '1h', or '300' into seconds."""
    if isinstance(value, int):
        return value
    raw = value.strip().lower()
    if not raw:
        return default
    if raw.isdigit():
        return int(raw)
    unit = raw[-1]
    num = raw[:-1]
    if not num.isdigit():
        return default
    amount = int(num)
    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return amount * multipliers.get(unit, 1)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "identity-service"
    port: int = 8001
    database_url: str = "postgresql://udemy_admin:udemy_secret_pass@postgres:5432/identity_db"
    redis_url: str = "redis://:redis_secret_pass@redis:6379/0"
    rabbitmq_url: str = "amqp://udemy_mq:udemy_mq_pass@rabbitmq:5672/"
    jwt_access_secret: str = "dev_jwt_access_secret_change_in_prod_32chars"
    jwt_refresh_secret: str = "dev_jwt_refresh_secret_change_in_prod_32chars"
    jwt_access_ttl: str = "15m"
    jwt_refresh_ttl: str = "7d"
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

    @property
    def access_ttl_seconds(self) -> int:
        return parse_ttl_seconds(self.jwt_access_ttl, 900)

    @property
    def refresh_ttl_seconds(self) -> int:
        return parse_ttl_seconds(self.jwt_refresh_ttl, 604800)


@lru_cache
def get_settings() -> Settings:
    return Settings()
