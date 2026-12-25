from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "order-payment-service"
    port: int = 8003
    database_url: str = "postgresql://udemy_admin:udemy_secret_pass@postgres:5432/order_db"
    redis_url: str = "redis://:redis_secret_pass@redis:6379/2"
    rabbitmq_url: str = "amqp://udemy_mq:udemy_mq_pass@rabbitmq:5672/"
    catalog_service_url: str = "http://catalog-service:8002"
    jwt_access_secret: str = "dev_jwt_access_secret_change_in_prod_32chars"
    jwt_algorithm: str = "HS256"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    payment_sandbox_mode: bool = True
    frontend_url: str = "http://localhost:3000"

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
    def has_live_stripe_key(self) -> bool:
        key = self.stripe_secret_key.strip()
        return key.startswith("sk_") and "placeholder" not in key.lower()

    @property
    def mock_payments_enabled(self) -> bool:
        # A production Stripe key means real sales, even if the sandbox flag was left on.
        return self.payment_sandbox_mode and not self.stripe_secret_key.strip().startswith(
            ("sk_live_", "rk_live_")
        )

    @property
    def has_live_webhook_secret(self) -> bool:
        sec = self.stripe_webhook_secret.strip()
        return sec.startswith("whsec_") and "placeholder" not in sec.lower()


@lru_cache
def get_settings() -> Settings:
    return Settings()
