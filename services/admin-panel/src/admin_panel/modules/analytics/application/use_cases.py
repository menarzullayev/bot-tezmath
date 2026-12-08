from typing import Any, Protocol


class AnalyticsStore(Protocol):
    async def overview(self) -> dict[str, Any]: ...

    async def daily(self, days: int) -> list[dict[str, Any]]: ...


async def overview(store: AnalyticsStore) -> dict[str, Any]:
    return await store.overview()


async def daily(store: AnalyticsStore, days: int) -> list[dict[str, Any]]:
    return await store.daily(days)
