"""Builds the concrete adapters for the presentation layer (only runtime imports infrastructure)."""

from tezmath_gateway.modules.admin.infrastructure.sqlite_stats import SqliteAdminStatsStore
from tezmath_gateway.modules.chat.infrastructure.sqlite_chat import SqliteChatStore
from tezmath_gateway.modules.notifications.infrastructure.rabbit_broadcast import UnwiredBroadcaster
from tezmath_gateway.modules.premium.infrastructure.payment_http import PaymentHttpGateway
from tezmath_gateway.modules.premium.infrastructure.sqlite_premium import SqlitePremiumStore
from tezmath_gateway.modules.rate_limit.infrastructure.limiter import RedisOrMemoryRateLimit
from tezmath_gateway.modules.rendering.infrastructure.renderer import LatexRenderer
from tezmath_gateway.modules.solutions.infrastructure.claude import AnthropicSolver
from tezmath_gateway.modules.solutions.infrastructure.sqlite_solutions import SqliteSolutionStore
from tezmath_gateway.modules.users.infrastructure.sqlite_users import SqliteUserStore
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.shared.config import get_settings


def build_container() -> Container:
    return Container(
        users=SqliteUserStore(),
        solutions=SqliteSolutionStore(),
        solver=AnthropicSolver(),
        premium=SqlitePremiumStore(),
        payments=PaymentHttpGateway(),
        chat=SqliteChatStore(),
        limiter=RedisOrMemoryRateLimit(get_settings().redis_url),
        renderer=LatexRenderer(),
        admin_stats=SqliteAdminStatsStore(),
        broadcaster=UnwiredBroadcaster(),
    )
