from typing import Protocol


class RateLimit(Protocol):
    async def is_allowed(self, user_id: int, is_premium: bool) -> tuple[bool, int]: ...
