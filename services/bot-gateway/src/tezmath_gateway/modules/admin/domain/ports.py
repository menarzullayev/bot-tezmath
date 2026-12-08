from typing import Any, Protocol


class AdminStatsStore(Protocol):
    async def stats(self) -> dict[str, Any]: ...
