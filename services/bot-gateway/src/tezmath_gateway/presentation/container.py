"""Dependencies handed to the handlers (filled by runtime/wiring.py; presentation never imports infrastructure)."""

from dataclasses import dataclass

from tezmath_gateway.modules.admin.domain.ports import AdminStatsStore
from tezmath_gateway.modules.chat.domain.ports import ChatStore
from tezmath_gateway.modules.notifications.domain.ports import Broadcaster
from tezmath_gateway.modules.premium.domain.ports import PaymentGateway, PremiumStore
from tezmath_gateway.modules.rate_limit.domain.ports import RateLimit
from tezmath_gateway.modules.rendering.domain.ports import Renderer
from tezmath_gateway.modules.solutions.domain.ports import SolutionStore, Solver
from tezmath_gateway.modules.users.domain.ports import UserStore


@dataclass(frozen=True)
class Container:
    users: UserStore
    solutions: SolutionStore
    solver: Solver
    premium: PremiumStore
    payments: PaymentGateway
    chat: ChatStore
    limiter: RateLimit
    renderer: Renderer
    admin_stats: AdminStatsStore
    broadcaster: Broadcaster
