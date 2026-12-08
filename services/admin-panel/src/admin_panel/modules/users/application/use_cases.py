from typing import Any, Protocol


class UserStore(Protocol):
    async def list_users(
        self, page: int, per_page: int, search: str, is_premium: bool | None
    ) -> dict[str, Any]: ...

    async def set_banned(self, user_id: int, banned: bool) -> None: ...


async def list_users(
    store: UserStore, page: int, per_page: int, search: str, is_premium: bool | None
) -> dict[str, Any]:
    return await store.list_users(page, per_page, search, is_premium)


async def toggle_ban(store: UserStore, user_id: int, banned: bool) -> None:
    await store.set_banned(user_id, banned)
