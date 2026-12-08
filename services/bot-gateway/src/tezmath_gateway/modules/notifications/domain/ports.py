from typing import Protocol


class Broadcaster(Protocol):
    async def publish(self, message: str) -> str: ...
