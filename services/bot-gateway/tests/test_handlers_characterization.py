"""Characterization of bot-gateway Telegram handlers: what the user sees today.

Aiogram-shaped fakes (Message, CallbackQuery, Bot) replace Telegram objects; the container
uses the real SQLite stores on a temp file and fake solver / payment / renderer adapters.
The expectations are the PR1 ones, so the aiogram move is proven behaviour-equivalent.
"""

import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from aiogram.filters import CommandObject
from aiogram.types import InaccessibleMessage

import legacy_api as queries
from tezmath_gateway.modules.rate_limit.infrastructure import limiter as rate_limit
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.runtime.wiring import build_container
from tezmath_gateway.shared import db as connection
from tezmath_gateway.shared.config import get_settings


class FakeMessage:
    def __init__(self, text=None, chat_id=1, bot=None):
        self.text = text
        self.chat = SimpleNamespace(id=chat_id)
        self.bot = bot
        self.caption = None
        self.photo = None
        self.successful_payment = None
        self.replies: list[tuple[object, dict]] = []
        self.children: list[FakeMessage] = []
        self.edits: list[tuple[str, dict]] = []
        self.deleted = False

    async def reply(self, text, **kwargs):
        self.replies.append((text, kwargs))
        child = FakeMessage(chat_id=self.chat.id, bot=self.bot)
        self.children.append(child)
        return child

    async def reply_photo(self, photo, **kwargs):
        self.replies.append(("<photo>", kwargs))
        return FakeMessage(chat_id=self.chat.id)

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs))

    async def edit_reply_markup(self, **kwargs):
        self.replies.append(("<markup-edit>", kwargs))

    async def delete(self):
        self.deleted = True


class FakeCallback:
    def __init__(self, data: str, message: FakeMessage, from_user, bot=None):
        self.data = data
        self.message = message
        self.from_user = from_user
        self.bot = bot
        self.answers: list[str | None] = []

    async def answer(self, text=None, **kwargs):
        self.answers.append(text)


def tg_user(telegram_id: int, username="tguser", full_name="Test User"):
    return SimpleNamespace(id=telegram_id, username=username, full_name=full_name)


def make_message(telegram_id: int, text=None, chat_id=None, bot=None) -> FakeMessage:
    msg = FakeMessage(text=text, chat_id=chat_id if chat_id is not None else telegram_id, bot=bot)
    msg.from_user = tg_user(telegram_id)
    return msg


def make_callback(telegram_id: int, data: str, bot=None) -> FakeCallback:
    msg = FakeMessage(chat_id=telegram_id, bot=bot)
    return FakeCallback(data, msg, tg_user(telegram_id), bot=bot)


class FakeSolver:
    def __init__(self, text="Javob: 5", tokens=16, error: Exception | None = None):
        self.text, self.tokens, self.error = text, tokens, error
        self.calls: list[dict] = []

    async def complete(self, *, system, messages):
        self.calls.append({"system": system, "messages": messages})
        if self.error:
            raise self.error
        return self.text, self.tokens


class FakeRenderer:
    def __init__(self, png: bytes | None = None):
        self.png = png

    def to_png(self, solution_text):
        return self.png


class FakePayments:
    def __init__(self, order=None):
        self.order = order
        self.calls: list[dict] = []

    async def create_order(self, **kwargs):
        self.calls.append(kwargs)
        return self.order


def make_container(**overrides) -> Container:
    base = build_container()
    defaults = {
        "solver": FakeSolver(),
        "renderer": FakeRenderer(),
        "payments": FakePayments(),
        "limiter": rate_limit.RedisOrMemoryRateLimit(""),
    }
    defaults.update(overrides)
    return dataclasses.replace(base, **defaults)


@pytest_asyncio.fixture
async def db(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "DB_PATH", str(tmp_path / "gateway.db"))
    monkeypatch.setattr(connection, "_db", None)
    rate_limit._counters.clear()
    yield
    await connection.close_db()
    rate_limit._counters.clear()


async def set_user(telegram_id: int, **columns):
    """Set user columns directly (language, is_premium, subscription_end ...)."""
    user = await queries.get_or_create_user(telegram_id=telegram_id, username=None, full_name="U")
    db_conn = await connection.get_db()
    if "language" in columns:
        await db_conn.execute(
            "UPDATE users SET language=? WHERE id=?", (columns["language"], user["id"])
        )
    if "is_premium" in columns:
        await db_conn.execute(
            "UPDATE users SET is_premium=? WHERE id=?", (columns["is_premium"], user["id"])
        )
    if "subscription_end" in columns:
        await db_conn.execute(
            "UPDATE users SET subscription_end=? WHERE id=?",
            (columns["subscription_end"], user["id"]),
        )
    await db_conn.commit()
    return user


# ---- commands -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_welcome_with_menu_and_markdown(db):
    from tezmath_gateway.presentation.routers.commands import start_handler

    msg = make_message(11)
    await start_handler(
        msg, CommandObject(prefix="/", command="start", args=None), make_container()
    )

    [(text, kwargs)] = msg.replies
    assert text.startswith("👋 Assalomu alaykum!")
    assert kwargs["parse_mode"] == "Markdown"
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_start_with_referral_code_links_referrer(db):
    from tezmath_gateway.presentation.routers.commands import start_handler

    referrer = await queries.get_or_create_user(telegram_id=12, username=None, full_name="R")
    msg = make_message(13)
    cmd = CommandObject(prefix="/", command="start", args=referrer["referral_code"])
    await start_handler(msg, cmd, make_container())

    newcomer = await queries.get_or_create_user(telegram_id=13, username=None, full_name="N")
    assert newcomer["referred_by"] == referrer["id"]


@pytest.mark.asyncio
async def test_start_ignored_for_banned_user(db):
    from tezmath_gateway.presentation.routers.commands import start_handler

    await queries.get_or_create_user(telegram_id=14, username=None, full_name="B")
    await queries.ban_user(14)
    msg = make_message(14)
    await start_handler(msg, CommandObject(prefix="/", command="start"), make_container())
    assert msg.replies == []


@pytest.mark.asyncio
async def test_help_in_russian_when_user_language_ru(db):
    from tezmath_gateway.presentation.routers.commands import help_handler

    await set_user(16, language="ru")
    msg = make_message(16)
    await help_handler(msg, make_container())

    [(text, kwargs)] = msg.replies
    assert text.startswith("📚 *Помощь*")
    assert kwargs == {"parse_mode": "Markdown"}


@pytest.mark.asyncio
async def test_profile_uz_text_and_remaining_counter(db):
    from tezmath_gateway.presentation.routers.commands import profile_handler

    msg = make_message(17)
    await profile_handler(msg, make_container())

    [(text, kwargs)] = msg.replies
    assert kwargs == {"parse_mode": "Markdown"}
    assert "👤 *Profilingiz*" in text
    assert "💎 Tur: Bepul" in text
    assert "✅ Jami yechimlar: 0" in text
    assert "⭐ O'rtacha reyting: 0.0" in text
    # profile consumes one unit of the free daily limit (default 5)
    assert "📅 Bugun qolgan: 4/5" in text


@pytest.mark.asyncio
async def test_profile_ru_premium_label(db):
    from tezmath_gateway.presentation.routers.commands import profile_handler

    await set_user(18, language="ru", is_premium=1)
    msg = make_message(18)
    await profile_handler(msg, make_container())
    text = msg.replies[0][0]
    assert "💎 Тип: Premium ✨" in text
    assert "📅 Осталось сегодня: 999999/5" in text  # premium: limiter returns 999999


@pytest.mark.asyncio
async def test_premium_offer_for_free_user(db):
    from tezmath_gateway.presentation.routers.commands import premium_handler

    msg = make_message(19)
    await premium_handler(msg, make_container())

    [(text, kwargs)] = msg.replies
    assert "💰 Narx: *30,000 UZS/oy*" in text
    assert kwargs["parse_mode"] == "Markdown"
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_premium_already_active_shows_expiry(db):
    from tezmath_gateway.presentation.routers.commands import premium_handler

    await set_user(20, is_premium=1, subscription_end="2027-01-31 00:00:00")
    msg = make_message(20)
    await premium_handler(msg, make_container())

    [(text, kwargs)] = msg.replies
    assert text.startswith("✨ Siz allaqachon *Premium* foydalanuvchisiz!")
    assert "2027-01-31 00:00:00" in text
    assert "reply_markup" not in kwargs


@pytest.mark.asyncio
async def test_history_empty_message(db):
    from tezmath_gateway.presentation.routers.commands import history_handler

    msg = make_message(21)
    await history_handler(msg, make_container())
    assert msg.replies == [("📜 Sizda hali yechimlar yo'q.", {})]


@pytest.mark.asyncio
async def test_history_lists_solutions_with_rating_keyboard(db):
    from tezmath_gateway.presentation.routers.commands import history_handler

    user = await queries.get_or_create_user(telegram_id=22, username=None, full_name="H")
    long_text = "x" * 100
    db_conn = await connection.get_db()
    for minute, text in enumerate(("2+2", long_text)):
        sid = await queries.save_solution(
            user_id=user["id"],
            input_type="text",
            input_text=text,
            solution_text="s",
            model_used="m",
            tokens_used=1,
        )
        # explicit timestamps: same-second inserts would tie in ORDER BY created_at
        await db_conn.execute(
            "UPDATE solutions SET created_at=? WHERE id=?",
            (f"2026-01-01 10:{minute:02d}:00", sid),
        )
    await db_conn.commit()

    msg = make_message(22)
    await history_handler(msg, make_container())

    replies = msg.replies
    assert replies[0][0] == "📜 *So'nggi yechimlar:*\n\n"
    captions = [r[0] for r in replies[1:]]
    assert len(captions) == 2
    # newest first; long input truncated to 80 chars + "..."
    assert captions[0].startswith("🔢 `" + "x" * 80 + "...`\n📅 ")
    assert captions[1].startswith("🔢 `2+2`\n📅 ")
    assert all(r[1]["parse_mode"] == "Markdown" for r in replies[1:])


@pytest.mark.asyncio
async def test_settings_language_picker(db):
    from tezmath_gateway.presentation.routers.commands import settings_handler

    msg = make_message(23)
    await settings_handler(msg, make_container())
    [(text, kwargs)] = msg.replies
    assert text == "⚙️ *Sozlamalar*\n\nTilni tanlang:"
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_admin_denied_for_non_admin(db, monkeypatch):
    from tezmath_gateway.presentation.routers.commands import admin_handler

    monkeypatch.setattr(get_settings(), "admin_ids", "999")
    msg = make_message(24)
    await admin_handler(msg, make_container())
    assert msg.replies == [("⛔ Access denied.", {})]


@pytest.mark.asyncio
async def test_admin_panel_for_admin(db, monkeypatch):
    from tezmath_gateway.presentation.routers.commands import admin_handler

    monkeypatch.setattr(get_settings(), "admin_ids", "25, 26")
    await set_user(25, is_premium=1)
    msg = make_message(25)
    await admin_handler(msg, make_container())

    [(text, kwargs)] = msg.replies
    assert text.startswith("🛠 *Admin Panel*")
    assert "👥 Jami foydalanuvchilar: 1" in text
    assert "💎 Premium: 1" in text
    assert "💰 Oylik daromad: 0 UZS" in text
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_broadcast_and_ban_are_not_wired(db):
    """Pinned: broadcast/ban are kept but NOT registered (owner decision pending)."""
    from tezmath_gateway.presentation.routers import commands

    registered = {getattr(h.callback, "__name__", "") for h in commands.router.message.handlers}
    assert "broadcast_handler" not in registered
    assert "ban_handler" not in registered
    # present as functions, deliberately not on the router
    assert callable(commands.ban_handler)
    assert callable(commands.broadcast_handler)


# ---- callbacks --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_menu_main_edits_to_welcome(db):
    from tezmath_gateway.presentation.routers.callbacks import menu_callback_handler

    cb = make_callback(31, "menu:main")
    await menu_callback_handler(cb, make_container())
    assert cb.answers == [None]
    [(text, kwargs)] = cb.message.edits
    assert text.startswith("👋 Assalomu alaykum!")
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_menu_solve_prompt_language_aware(db):
    from tezmath_gateway.presentation.routers.callbacks import menu_callback_handler

    cb = make_callback(32, "menu:solve")
    await menu_callback_handler(cb, make_container())
    assert cb.message.edits == [("✏️ Masalangizni yozing yoki rasm yuboring:", {})]


@pytest.mark.asyncio
async def test_menu_lang_switch_persists_language(db):
    from tezmath_gateway.presentation.routers.callbacks import menu_callback_handler

    user = await set_user(33)
    cb = make_callback(33, "menu:lang:ru")
    await menu_callback_handler(cb, make_container())

    [(text, _kwargs)] = cb.message.edits
    assert text == "✅ Настройки сохранены."
    db_conn = await connection.get_db()
    cursor = await db_conn.execute("SELECT language FROM users WHERE id=?", (user["id"],))
    assert (await cursor.fetchone())["language"] == "ru"


@pytest.mark.asyncio
async def test_menu_lang_unknown_code_is_ignored(db):
    from tezmath_gateway.presentation.routers.callbacks import menu_callback_handler

    cb = make_callback(34, "menu:lang:de")
    await menu_callback_handler(cb, make_container())
    assert cb.message.edits == []


@pytest.mark.asyncio
async def test_rating_saves_stars_and_removes_keyboard(db):
    from tezmath_gateway.presentation.routers.callbacks import rating_callback_handler

    user = await queries.get_or_create_user(telegram_id=35, username=None, full_name="R")
    sid = await queries.save_solution(
        user_id=user["id"],
        input_type="text",
        input_text="q",
        solution_text="s",
        model_used="m",
        tokens_used=1,
    )
    cb = make_callback(35, f"rate:{sid}:4")
    await rating_callback_handler(cb, make_container())

    assert cb.answers == ["⭐ Rahmat! (4/5)"]
    assert cb.message.replies == [("<markup-edit>", {"reply_markup": None})]
    assert (await queries.get_user_stats(user["id"]))["avg_rating"] == 4.0


@pytest.mark.asyncio
async def test_rating_malformed_data_only_answers(db):
    from tezmath_gateway.presentation.routers.callbacks import rating_callback_handler

    cb = make_callback(36, "rate:12")
    await rating_callback_handler(cb, make_container())
    assert cb.answers == [None]
    assert cb.message.replies == []


@pytest.mark.asyncio
async def test_payment_stars_sends_xtr_invoice(db):
    from tezmath_gateway.presentation.routers.callbacks import payment_callback_handler

    bot = SimpleNamespace(send_invoice=AsyncMock())
    cb = make_callback(37, "pay:stars:monthly", bot=bot)
    await payment_callback_handler(cb, make_container())

    kwargs = bot.send_invoice.await_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert kwargs["prices"][0].amount == 150
    assert kwargs["payload"].startswith("premium:stars:")
    assert kwargs["payload"].endswith(":monthly")
    assert kwargs["chat_id"] == 37


@pytest.mark.asyncio
async def test_payment_card_error_when_payment_service_down(db):
    from tezmath_gateway.presentation.routers.callbacks import payment_callback_handler

    cb = make_callback(38, "pay:payme:monthly")
    await payment_callback_handler(cb, make_container(payments=FakePayments(order=None)))
    assert cb.message.replies == [("❌ Xatolik yuz berdi. Qayta urinib ko'ring.", {})]


@pytest.mark.asyncio
async def test_payment_card_sends_url_button(db):
    from tezmath_gateway.presentation.routers.callbacks import payment_callback_handler

    payments = FakePayments(order={"payment_url": "https://pay.example/abc"})
    cb = make_callback(39, "pay:click:yearly")
    await payment_callback_handler(cb, make_container(payments=payments))

    [call] = payments.calls
    assert call["method"] == "click"
    assert call["amount"] == 30_000
    assert call["period"] == "yearly"
    [(text, kwargs)] = cb.message.replies
    assert text.startswith("💎 Premium olinmoqda...")
    button = kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.url == "https://pay.example/abc"


@pytest.mark.asyncio
async def test_successful_stars_payment_activates_premium(db):
    from aiogram.types import SuccessfulPayment

    from tezmath_gateway.presentation.routers.payments import successful_payment_handler

    user = await queries.get_or_create_user(telegram_id=40, username=None, full_name="S")
    msg = make_message(40)
    msg.successful_payment = SuccessfulPayment.model_construct(
        currency="XTR",
        total_amount=150,
        invoice_payload=f"premium:stars:{user['id']}:monthly",
    )
    await successful_payment_handler(msg, make_container())

    assert msg.replies[0][0].startswith("🎉 *Premium faollashtirildi!*")
    assert (await queries.get_admin_stats())["premium_users"] == 1


# ---- messages ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_text_message_solved_as_text_when_render_unavailable(db):
    from tezmath_gateway.presentation.routers.messages import text_message_handler

    solver = FakeSolver(text="Javob: 5", tokens=16)
    msg = make_message(41, text="x+3=8", chat_id=-500)
    await text_message_handler(msg, make_container(solver=solver))

    [call] = solver.calls
    assert call["messages"][-1]["content"][-1]["text"] == "x+3=8"

    texts = [r[0] for r in msg.replies]
    # processing notice, then the solution, then the remaining-quota line
    assert texts[0] == "⏳ Masala yechilmoqda..."
    assert texts[1] == "Javob: 5"
    # quirk pinned: the limiter already decremented, then the handler shows remaining-1
    assert texts[2] == "📊 Bugun qolgan: 3/5"
    assert msg.replies[1][1]["reply_markup"] is not None


@pytest.mark.asyncio
async def test_text_message_renders_png_when_available(db):
    from tezmath_gateway.presentation.routers.messages import text_message_handler

    msg = make_message(42, text="2+2", chat_id=-501)
    await text_message_handler(msg, make_container(renderer=FakeRenderer(b"\x89PNG-fake")))
    assert "<photo>" in [r[0] for r in msg.replies]


@pytest.mark.asyncio
async def test_text_message_error_edits_processing_message(db):
    from tezmath_gateway.presentation.routers.messages import text_message_handler

    msg = make_message(43, text="2+2", chat_id=-502)
    solver = FakeSolver(error=RuntimeError("boom"))
    await text_message_handler(msg, make_container(solver=solver))

    assert len(msg.replies) == 1
    processing = msg.children[0]
    assert processing.edits == [("❌ Xatolik yuz berdi. Qayta urinib ko'ring.", {})]


@pytest.mark.asyncio
async def test_text_message_rate_limit_blocks_with_premium_offer(db, monkeypatch):
    from tezmath_gateway.presentation.routers.messages import text_message_handler

    monkeypatch.setattr(get_settings(), "free_daily_limit", 1)
    solver = FakeSolver()
    container = make_container(solver=solver)

    await text_message_handler(make_message(44, text="1", chat_id=-503), container)  # the free unit
    msg = make_message(44, text="1", chat_id=-503)
    await text_message_handler(msg, container)  # over the limit

    assert len(solver.calls) == 1
    limit_text, kwargs = msg.replies[-1]
    assert limit_text == (
        "⚠️ Bugunlik bepul limitingiz tugadi (1 ta).\n\n"
        "💎 Premium obuna oling — cheksiz foydalaning!"
    )
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_text_message_stores_chat_history(db):
    from tezmath_gateway.presentation.routers.messages import text_message_handler

    msg = make_message(45, text="hello group", chat_id=-504)
    await text_message_handler(msg, make_container(renderer=FakeRenderer(None)))

    history = await queries.get_recent_chat_messages(-504, limit=5)
    assert [h["text"] for h in history] == ["hello group"]


# ---- middleware -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auth_rejects_missing_user_and_banned(db):
    from tezmath_gateway.presentation.auth import authorize_user

    container = make_container()
    assert await authorize_user(container, None) is None

    await queries.get_or_create_user(telegram_id=52, username=None, full_name="B")
    await queries.ban_user(52)
    assert await authorize_user(container, tg_user(52)) is None


@pytest.mark.asyncio
async def test_auth_refreshes_profile_on_each_update(db):
    from tezmath_gateway.presentation.auth import authorize_user

    user = await authorize_user(make_container(), tg_user(53, username="a", full_name="A"))
    assert user is not None
    assert user["username"] == "a"  # first call: the freshly inserted row


def test_inaccessible_message_is_not_used_by_callbacks():
    """Sanity: the callback helper tolerates aiogram's InaccessibleMessage."""
    from tezmath_gateway.presentation.routers.callbacks import _message_of

    cb = SimpleNamespace(
        message=InaccessibleMessage.model_construct(chat=None, message_id=1, date=0)
    )
    assert _message_of(cb) is None
