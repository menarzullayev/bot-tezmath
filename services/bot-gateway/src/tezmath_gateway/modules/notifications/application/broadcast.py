"""Broadcast fan-out: one background worker sends each job to every active user, paced.

publish() returns at once; the worker never blocks the handler. Sends are spaced below
Telegram's global limit (about 30 messages per second to different chats), and a flood
wait from Telegram pauses the whole queue for the time it asks for.
"""

import asyncio
import itertools
import logging
import time
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

GLOBAL_MESSAGES_PER_SECOND = 25
MAX_ATTEMPTS_PER_RECIPIENT = 3


class FloodWaitError(Exception):
    """The sender was told by Telegram to back off for `seconds`; the message is retried."""

    def __init__(self, seconds: float) -> None:
        super().__init__(f"flood wait {seconds}s")
        self.seconds = seconds


class SendRejectedError(Exception):
    """The recipient cannot receive the message (blocked the bot, deactivated); it is skipped."""


class Pacer:
    """Reserves send slots `1 / per_second` apart; each call waits for its own slot."""

    def __init__(
        self,
        per_second: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self._interval = 1.0 / per_second
        self._next_slot = 0.0
        self._clock = clock
        self._sleep = sleep

    async def wait(self) -> None:
        now = self._clock()
        slot = max(now, self._next_slot)
        self._next_slot = slot + self._interval
        if slot > now:
            await self._sleep(slot - now)


class BroadcastService:
    def __init__(
        self,
        *,
        recipients: Callable[[], Awaitable[list[int]]],
        send: Callable[[int, str], Awaitable[None]],
        pacer: Pacer | None = None,
    ) -> None:
        self._recipients = recipients
        self._send = send
        self._pacer = pacer or Pacer(GLOBAL_MESSAGES_PER_SECOND)
        self._jobs: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._ids = itertools.count(1)

    async def publish(self, text: str) -> str:
        job_id = f"broadcast-{next(self._ids)}"
        self._jobs.put_nowait((job_id, text))
        if self._worker is None or self._worker.done():
            self._worker = asyncio.get_running_loop().create_task(self._run())
        return job_id

    async def join(self) -> None:
        """Wait until every queued job has been delivered (used by tests and shutdown)."""
        await self._jobs.join()

    async def _run(self) -> None:
        while True:
            job_id, text = await self._jobs.get()
            try:
                await self._deliver(job_id, text)
            finally:
                self._jobs.task_done()

    async def _deliver(self, job_id: str, text: str) -> None:
        sent = failed = 0
        for chat_id in await self._recipients():
            if await self._send_one(chat_id, text):
                sent += 1
            else:
                failed += 1
        logger.info(f"{job_id} finished: sent={sent} failed={failed}")

    async def _send_one(self, chat_id: int, text: str) -> bool:
        for _attempt in range(MAX_ATTEMPTS_PER_RECIPIENT):
            await self._pacer.wait()
            try:
                await self._send(chat_id, text)
                return True
            except FloodWaitError as exc:
                logger.warning(f"flood wait {exc.seconds}s on broadcast")
                await asyncio.sleep(exc.seconds)
            except SendRejectedError:
                return False
            except Exception:
                logger.exception(f"broadcast send to {chat_id} failed")
                return False
        return False
