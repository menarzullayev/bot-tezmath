"""Alembic environment for bot-gateway: DATABASE_URL names the database (0008.43).

Own revision table `alembic_version_gateway`: one PostgreSQL database is shared by the services,
so each keeps its own history. Every table of this service is in `metadata`; migrations are
create-if-missing and never drop data.
"""

import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from tezmath_gateway.shared.db import async_url
from tezmath_gateway.shared.schema import metadata

VERSION_TABLE = "alembic_version_gateway"
# Each table has one owner: payment creates `transactions`, this service only reads and writes it.
NOT_MANAGED = {"transactions"}

config = context.config
_DEFAULT_SQLITE = "sqlite:///tezmath.db"
_URL = async_url(os.environ.get("DATABASE_URL") or _DEFAULT_SQLITE).render_as_string(
    hide_password=False
)
config.set_main_option("sqlalchemy.url", _URL.replace("%", "%%"))
target_metadata = metadata


def include_object(obj: object, name: str | None, type_: str, *_args: object) -> bool:
    return not (type_ == "table" and name in NOT_MANAGED)


def _run_sync(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        version_table=VERSION_TABLE,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    engine = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with engine.connect() as connection:
        await connection.run_sync(_run_sync)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=_URL,
        target_metadata=target_metadata,
        include_object=include_object,
        version_table=VERSION_TABLE,
        literal_binds=True,
        render_as_batch=_URL.startswith("sqlite"),
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(_run_async())
