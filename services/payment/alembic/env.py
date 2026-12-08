"""Alembic environment: DATABASE_URL names the database; only `transactions` is managed (0008.45).

`users` is owned by bot-gateway and is excluded from autogenerate and from every migration.
"""

import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from tezmath_payment.shared.db import async_url
from tezmath_payment.shared.schema import metadata

config = context.config
_URL = async_url(os.environ["DATABASE_URL"]).render_as_string(hide_password=False)
config.set_main_option("sqlalchemy.url", _URL.replace("%", "%%"))
target_metadata = metadata
# Shared PostgreSQL database with the other tezmath services: each keeps its own revision table.
VERSION_TABLE = "alembic_version_payment"


def include_object(obj: object, name: str | None, type_: str, *_args: object) -> bool:
    if type_ == "table":
        return name == "transactions"
    return True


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
