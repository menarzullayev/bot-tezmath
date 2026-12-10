"""Settings, one class per concern; each is read lazily so the boot requirements stay as before."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    # placeholder defaults; the real values always come from the environment
    admin_secret: str = "changeme"  # noqa: S105
    jwt_secret: str = "changeme"  # noqa: S105
    admin_password_hash: str = ""


class DBSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str


class BroadcastSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    rabbitmq_url: str


@lru_cache
def get_auth_settings() -> AuthSettings:
    return AuthSettings()


@lru_cache
def get_db_settings() -> DBSettings:
    return DBSettings()


@lru_cache
def get_broadcast_settings() -> BroadcastSettings:
    return BroadcastSettings()


class ObservabilitySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    sentry_dsn: str = ""
    probe_port: int = 9125  # loopback probes; one port per service (0008.22)
    hc_ping_key: str = ""
    hc_slug: str = "bot-tezmath-admin-panel"  # one check per process (0008.11b)
