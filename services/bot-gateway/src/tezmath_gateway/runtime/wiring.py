"""Builds the concrete adapters for the presentation layer (only runtime imports infrastructure)."""

from aiogram import Bot

from tezmath_gateway.modules.admin.infrastructure.repository import SqlAdminStatsStore
from tezmath_gateway.modules.chat.infrastructure.repository import SqlChatStore
from tezmath_gateway.modules.notifications.infrastructure.telegram_broadcast import (
    TelegramBroadcaster,
)
from tezmath_gateway.modules.premium.infrastructure.payment_http import PaymentHttpGateway
from tezmath_gateway.modules.premium.infrastructure.repository import SqlPremiumStore
from tezmath_gateway.modules.rate_limit.infrastructure.limiter import RedisOrMemoryRateLimit
from tezmath_gateway.modules.rendering.infrastructure.renderer import LatexRenderer
from tezmath_gateway.modules.solutions.infrastructure.claude import AnthropicSolver
from tezmath_gateway.modules.solutions.infrastructure.repository import SqlSolutionStore
from tezmath_gateway.modules.users.infrastructure.repository import SqlUserStore
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.shared.config import get_settings


def build_container(bot: Bot) -> Container:
    users = SqlUserStore()
    return Container(
        users=users,
        solutions=SqlSolutionStore(),
        solver=AnthropicSolver(),
        premium=SqlPremiumStore(),
        payments=PaymentHttpGateway(),
        chat=SqlChatStore(),
        limiter=RedisOrMemoryRateLimit(get_settings().redis_url),
        renderer=LatexRenderer(),
        admin_stats=SqlAdminStatsStore(),
        broadcaster=TelegramBroadcaster(bot=bot, users=users),
    )
