from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    rabbitmq_url: str
    database_url: str
    bot_token: str
    health_port: int = 9122  # loopback probes; one port per service (0008.22)
    sentry_dsn: str = ""
    hc_ping_key: str = ""
    hc_slug: str = "bot-tezmath-notification"  # one check per process (0008.11b)


@lru_cache
def get_settings() -> Settings:
    return Settings()
