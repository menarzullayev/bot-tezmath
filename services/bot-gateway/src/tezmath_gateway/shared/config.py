from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Telegram (majburiy)
    bot_token: str
    webhook_secret: str = "dev_secret"
    webhook_url: str = ""
    # 0008.58: public port serves only /webhook; probes listen on loopback only
    webhook_port: int = 8080
    probe_port: int = 9120  # loopback probes; one port per service (0008.22)
    hc_ping_key: str = ""
    hc_slug: str = "bot-tezmath-bot-gateway"  # one check per process (0008.11b)

    # AI (majburiy)
    anthropic_api_key: str

    # Database
    sqlite_path: str = "tezmath.db"

    # Ixtiyoriy (hozircha ishlatilmaydi)
    database_url: str = ""
    redis_url: str = ""
    rabbitmq_url: str = ""
    internal_api_key: str = "changeme"

    # App
    environment: str = "development"
    log_level: str = "INFO"
    admin_ids: str = ""
    free_daily_limit: int = 5
    sentry_dsn: str = ""

    @property
    def admin_id_list(self) -> list[int]:
        return [int(x) for x in self.admin_ids.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
