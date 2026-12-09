from aiogram import Bot, Dispatcher

from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.routers import callbacks, commands, messages, payments
from tezmath_gateway.shared.context_aiogram import HandlerLogContext, UpdateLogContext


def build_dispatcher(container: Container) -> Dispatcher:
    dp = Dispatcher()
    dp.update.outer_middleware(UpdateLogContext())
    dp.message.middleware(HandlerLogContext())
    dp.callback_query.middleware(HandlerLogContext())
    dp.pre_checkout_query.middleware(HandlerLogContext())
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
