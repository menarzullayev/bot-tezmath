from aiogram import Bot, Dispatcher

from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.routers import callbacks, commands, messages, payments


def build_dispatcher(container: Container) -> Dispatcher:
    dp = Dispatcher()
    # Handlers receive the container by name (aiogram workflow data).
    dp["container"] = container
    # Order matters: commands first, as before (text handler excludes "/" commands).
    dp.include_router(commands.router)
    dp.include_router(messages.router)
    dp.include_router(callbacks.router)
    dp.include_router(payments.router)
    return dp


def build_bot(token: str) -> Bot:
    return Bot(token=token)
