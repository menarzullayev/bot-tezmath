"""0008.57: admin-only /broadcast and /ban, paced broadcast queue, ban effect on delivery."""

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import CommandObject
from aiogram.methods import SendMessage

import legacy_api as queries
from test_handlers_characterization import make_container, make_message
from tezmath_gateway.modules.notifications.application.broadcast import (
    BroadcastService,
    FloodWaitError,
    Pacer,
    SendRejectedError,
)
from tezmath_gateway.modules.notifications.infrastructure.telegram_broadcast import (
    TelegramBroadcaster,
)
from tezmath_gateway.modules.users.infrastructure.repository import SqlUserStore
from tezmath_gateway.presentation.routers.commands import ban_handler, broadcast_handler
from tezmath_gateway.shared.config import get_settings

ADMIN_ID = 900


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


class FakeBot:
    """Stands in for aiogram Bot: records sends and raises the scripted errors first."""

    def __init__(self, errors_by_chat: dict[int, list[Exception]] | None = None) -> None:
        self.sent: list[int] = []
        self.errors_by_chat = errors_by_chat or {}

    async def send_message(self, chat_id: int, text: str, **_: object) -> None:
        pending = self.errors_by_chat.get(chat_id)
        if pending:
            raise pending.pop(0)
        self.sent.append(chat_id)


class _OneUser:
    def __init__(self, telegram_id: int) -> None:
        self._ids = [telegram_id]

    async def active_telegram_ids(self) -> list[int]:
        return list(self._ids)


class RecordingBroadcaster:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def publish(self, message: str) -> str:
        self.texts.append(message)
        return "broadcast-test"


def _admin(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "admin_ids", str(ADMIN_ID))


def _cmd(name: str, args: str | None) -> CommandObject:
    return CommandObject(prefix="/", command=name, args=args)


# ---- paced queue (pure application code) -------------------------------------------------


@pytest.mark.asyncio
async def test_pacer_spaces_sends_by_interval():
    clock = FakeClock()
    pacer = Pacer(4, clock=clock.now, sleep=clock.sleep)

    for _ in range(3):
        await pacer.wait()

    assert clock.slept == [0.25, 0.25]  # 4 per second: the 2nd and 3rd send wait one slot each


@pytest.mark.asyncio
async def test_publish_returns_before_any_send_and_join_delivers_all():
    sent: list[int] = []

    async def send(chat_id: int, text: str) -> None:
        sent.append(chat_id)

    async def recipients() -> list[int]:
        return [1, 2, 3]

    clock = FakeClock()
    service = BroadcastService(
        recipients=recipients, send=send, pacer=Pacer(25, clock=clock.now, sleep=clock.sleep)
    )

    job_id = await service.publish("hello")
    assert job_id.startswith("broadcast-")
    assert sent == []  # the handler does not wait for delivery

    await service.join()
    assert sent == [1, 2, 3]
    assert len(clock.slept) == 2  # every send after the first is paced


@pytest.mark.asyncio
async def test_flood_wait_is_retried_and_rejected_recipient_is_skipped():
    attempts: dict[int, int] = {}

    async def send(chat_id: int, text: str) -> None:
        attempts[chat_id] = attempts.get(chat_id, 0) + 1
        if chat_id == 10 and attempts[chat_id] == 1:
            raise FloodWaitError(0)
        if chat_id == 20:
            raise SendRejectedError("bot was blocked")

    async def recipients() -> list[int]:
        return [10, 20, 30]

    service = BroadcastService(recipients=recipients, send=send)
    await service.publish("x")
    await service.join()

    assert attempts == {10: 2, 20: 1, 30: 1}  # 10 retried once, 20 skipped without retry


# ---- admin-only commands ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_broadcast_refused_for_non_admin(db, monkeypatch):
    _admin(monkeypatch)
    recorder = RecordingBroadcaster()
    container = make_container(broadcaster=recorder)

    msg = make_message(5)
    await broadcast_handler(msg, _cmd("broadcast", "hi all"), container)

    assert msg.replies == []
    assert recorder.texts == []


@pytest.mark.asyncio
async def test_broadcast_queued_for_admin(db, monkeypatch):
    _admin(monkeypatch)
    recorder = RecordingBroadcaster()
    container = make_container(broadcaster=recorder)

    msg = make_message(ADMIN_ID)
    await broadcast_handler(msg, _cmd("broadcast", "hi all"), container)

    assert recorder.texts == ["hi all"]
    [(text, _)] = msg.replies
    assert text == "✅ Broadcast queued: job_id=broadcast-test"


@pytest.mark.asyncio
async def test_broadcast_reaches_active_users_only(db, monkeypatch):
    _admin(monkeypatch)
    for telegram_id in (1, 2, 3):
        await queries.get_or_create_user(telegram_id=telegram_id, username=None, full_name="U")
    await queries.ban_user(3)

    bot = FakeBot()
    container = make_container(broadcaster=TelegramBroadcaster(bot=bot, users=SqlUserStore()))
    msg = make_message(ADMIN_ID)
    await broadcast_handler(msg, _cmd("broadcast", "news"), container)
    await container.broadcaster.join()

    assert sorted(bot.sent) == [1, 2, ADMIN_ID]  # banned user 3 gets nothing


@pytest.mark.asyncio
async def test_broadcast_forbidden_error_does_not_stop_queue(db, monkeypatch):
    _admin(monkeypatch)
    await queries.get_or_create_user(telegram_id=1, username=None, full_name="U")
    await queries.get_or_create_user(telegram_id=2, username=None, full_name="U")

    forbidden = TelegramForbiddenError(method=SendMessage(chat_id=1, text="x"), message="blocked")
    bot = FakeBot(errors_by_chat={1: [forbidden]})
    container = make_container(broadcaster=TelegramBroadcaster(bot=bot, users=SqlUserStore()))
    await broadcast_handler(make_message(ADMIN_ID), _cmd("broadcast", "news"), container)
    await container.broadcaster.join()

    assert 2 in bot.sent
    assert 1 not in bot.sent


@pytest.mark.asyncio
async def test_telegram_retry_after_is_translated_to_flood_wait():
    retry = TelegramRetryAfter(
        method=SendMessage(chat_id=1, text="x"), message="Too Many Requests", retry_after=0
    )
    bot = FakeBot(errors_by_chat={1: [retry]})
    broadcaster = TelegramBroadcaster(bot=bot, users=_OneUser(1))
    await broadcaster.publish("x")
    await broadcaster.join()

    assert bot.sent == [1]  # first attempt flood-waited, second attempt delivered


@pytest.mark.asyncio
async def test_ban_refused_for_non_admin(db, monkeypatch):
    _admin(monkeypatch)
    await queries.get_or_create_user(telegram_id=777, username=None, full_name="T")

    msg = make_message(5)
    await ban_handler(msg, _cmd("ban", "777"), make_container())

    assert msg.replies == []
    assert await queries.is_user_banned(777) is False


@pytest.mark.asyncio
async def test_admin_ban_blocks_the_target_from_the_bot(db, monkeypatch):
    _admin(monkeypatch)
    from tezmath_gateway.presentation.routers.commands import start_handler

    await queries.get_or_create_user(telegram_id=777, username=None, full_name="T")
    container = make_container()

    msg = make_message(ADMIN_ID)
    await ban_handler(msg, _cmd("ban", "777"), container)
    assert msg.replies[0][0] == "✅ User 777 banned."
    assert await queries.is_user_banned(777) is True

    target = make_message(777)
    await start_handler(target, _cmd("start", None), container)
    assert target.replies == []  # banned user is ignored by every command


@pytest.mark.asyncio
async def test_ban_rejects_non_numeric_id(db, monkeypatch):
    _admin(monkeypatch)
    msg = make_message(ADMIN_ID)
    await ban_handler(msg, _cmd("ban", "abc"), make_container())
    assert msg.replies[0][0] == "❌ Invalid telegram_id"
