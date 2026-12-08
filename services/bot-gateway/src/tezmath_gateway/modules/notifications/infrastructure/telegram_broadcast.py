"""Broadcast adapter: sends the queued text through the aiogram Bot (paced, see application)."""

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter

from tezmath_gateway.modules.notifications.application.broadcast import (
    BroadcastService,
    FloodWaitError,
    SendRejectedError,
)
from tezmath_gateway.modules.users.domain.ports import UserStore


class TelegramBroadcaster:
    def __init__(self, bot: Bot, users: UserStore) -> None:
        self._bot = bot
        self._service = BroadcastService(
            recipients=users.active_telegram_ids,
            send=self._send,
        )

    async def publish(self, message: str) -> str:
        return await self._service.publish(message)

    async def join(self) -> None:
        await self._service.join()

    async def _send(self, chat_id: int, text: str) -> None:
        try:
            await self._bot.send_message(chat_id=chat_id, text=text)
        except TelegramRetryAfter as exc:
            raise FloodWaitError(exc.retry_after) from exc
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            raise SendRejectedError(str(exc)) from exc
