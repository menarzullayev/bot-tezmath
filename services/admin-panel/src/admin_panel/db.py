from functools import lru_cache

import asyncpg
from pydantic_settings import BaseSettings, SettingsConfigDict

_pool: asyncpg.Pool | None = None


class DBSettings(BaseSettings):
    database_url: str

    model_config = SettingsConfigDict(env_file=".env")


@lru_cache
def get_db_settings() -> DBSettings:
    return DBSettings()  # type: ignore[call-arg]  # pydantic-settings reads required fields from env; mypy cannot see it


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=get_db_settings().database_url, min_size=2, max_size=10
        )
    return _pool
