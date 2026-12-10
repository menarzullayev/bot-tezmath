from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    redis_url: str
    payme_merchant_id: str = ""
    payme_secret_key: str = ""
    click_merchant_id: str = ""
    click_service_id: str = ""
    click_secret_key: str = ""
    internal_api_key: str
    bot_gateway_url: str = "http://bot-gateway:8000"
    sentry_dsn: str = ""
    probe_port: int = 9124  # loopback probes; one port per service (0008.22)
    hc_ping_key: str = ""
    hc_slug: str = "bot-tezmath-payment"  # one check per process (0008.11b)


@lru_cache
def get_settings() -> Settings:
    return Settings()
