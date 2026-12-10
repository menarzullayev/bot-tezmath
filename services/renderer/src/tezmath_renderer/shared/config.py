from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    s3_endpoint: str = "http://minio:9000"
    s3_bucket: str = "tezmath"
    # local-dev defaults only; production sets these in the environment
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"  # noqa: S105
    public_url: str = "http://localhost:9000"
    sentry_dsn: str = ""
    probe_port: int = 9123  # loopback probes; one port per service (0008.22)
    hc_ping_key: str = ""
    hc_slug: str = "bot-tezmath-renderer"  # one check per process (0008.11b)


@lru_cache
def get_settings() -> Settings:
    return Settings()
