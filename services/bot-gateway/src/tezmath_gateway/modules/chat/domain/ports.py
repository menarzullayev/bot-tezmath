from typing import Any, Protocol


class ChatStore(Protocol):
    async def save_message(
        self,
        *,
        chat_id: int,
        user_id: int,
        username: str | None,
        full_name: str,
        text: str | None,
        has_image: bool,
        image_desc: str | None,
        file_id: str | None = None,
    ) -> None: ...

    async def recent(self, chat_id: int, limit: int) -> list[dict[str, Any]]: ...
