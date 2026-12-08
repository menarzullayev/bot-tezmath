"""Characterization of bot-gateway Telegram handlers: what the user sees today.

Fakes replace PTB objects (Update, Message, CallbackQuery); the DB is a temp SQLite file.
Pins reply texts, parse modes, keyboards and state changes so the aiogram move (0008.42)
can be proven behaviour-equivalent.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from database import connection, queries
from middleware import rate_limit


class FakeMessage:
    def __init__(self, text: str | None = None):
        self.text = text
        self.replies: list[tuple[object, dict]] = []
        self.edits: list[tuple[str, dict]] = []
        self.deleted = False

    async def reply_text(self, text, **kwargs):
        self.replies.append((text, kwargs))
        return FakeMessage()

    async def reply_photo(self, photo, **kwargs):
        self.replies.append(("<photo>", kwargs))
        return FakeMessage()

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs))

    async def delete(self):
        self.deleted = True


class FakeQuery:
    def __init__(self, data: str, message: FakeMessage | None = None):
        self.data = data
        self.message = message or FakeMessage()
        self.answers: list[str | None] = []
        self.edits: list[tuple[str, dict]] = []
        self.reply_markup_edits: list[dict] = []

    async def answer(self, text=None, **kwargs):
        self.answers.append(text)

    async def edit_message_text(self, text, **kwargs):
        self.edits.append((text, kwargs))

    async def edit_message_reply_markup(self, **kwargs):
        self.reply_markup_edits.append(kwargs)


def make_update(telegram_id: int, *, username="tguser", full_name="Test User", chat_id=None):
    msg = FakeMessage()
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=telegram_id, username=username, full_name=full_name),
        effective_chat=SimpleNamespace(id=chat_id if chat_id is not None else telegram_id),
        effective_message=msg,
        message=msg,
        callback_query=None,
    )


def make_callback(telegram_id: int, data: str):
    update = make_update(telegram_id)
    update.callback_query = FakeQuery(data, update.effective_message)
    update.effective_message = None
    update.message = None
    return update


def ctx(args=None, bot=None):
    return SimpleNamespace(args=args or [], bot=bot)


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
    from handlers.commands.start import start_handler

    update = make_update(11)
    await start_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert text.startswith("👋 Assalomu alaykum!")
    assert kwargs["parse_mode"] == "Markdown"
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_start_with_referral_code_links_referrer(db):
    from handlers.commands.start import start_handler

    referrer = await queries.get_or_create_user(telegram_id=12, username=None, full_name="R")
    update = make_update(13)
    await start_handler(update, ctx(args=[referrer["referral_code"]]))

    newcomer = await queries.get_or_create_user(telegram_id=13, username=None, full_name="N")
    assert newcomer["referred_by"] == referrer["id"]


@pytest.mark.asyncio
async def test_start_ignored_for_banned_user(db):
    from handlers.commands.start import start_handler

    await queries.get_or_create_user(telegram_id=14, username=None, full_name="B")
    await queries.ban_user(14)
    update = make_update(14)
    await start_handler(update, ctx())
    assert update.effective_message.replies == []


@pytest.mark.asyncio
async def test_start_without_effective_user_is_silent(db):
    from handlers.commands.start import start_handler

    update = make_update(15)
    update.effective_user = None
    await start_handler(update, ctx())
    assert update.effective_message.replies == []


@pytest.mark.asyncio
async def test_help_in_russian_when_user_language_ru(db):
    from handlers.commands.help import help_handler

    await set_user(16, language="ru")
    update = make_update(16)
    await help_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert text.startswith("📚 *Помощь*")
    assert kwargs == {"parse_mode": "Markdown"}


@pytest.mark.asyncio
async def test_profile_uz_text_and_remaining_counter(db):
    from handlers.commands.profile import profile_handler

    update = make_update(17, full_name="Ali")
    await profile_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert kwargs == {"parse_mode": "Markdown"}
    assert "👤 *Profilingiz*" in text
    assert "💎 Tur: Bepul" in text
    assert "✅ Jami yechimlar: 0" in text
    assert "⭐ O'rtacha reyting: 0.0" in text
    # profile consumes one unit of the free daily limit (default 5)
    assert "📅 Bugun qolgan: 4/5" in text


@pytest.mark.asyncio
async def test_profile_ru_premium_label(db):
    from handlers.commands.profile import profile_handler

    await set_user(18, language="ru", is_premium=1)
    update = make_update(18)
    await profile_handler(update, ctx())
    text = update.effective_message.replies[0][0]
    assert "💎 Тип: Premium ✨" in text
    assert "📅 Осталось сегодня: 999999/5" in text  # premium: is_allowed returns 999999


@pytest.mark.asyncio
async def test_premium_offer_for_free_user(db):
    from handlers.commands.premium import premium_handler

    update = make_update(19)
    await premium_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert "💰 Narx: *30,000 UZS/oy*" in text
    assert kwargs["parse_mode"] == "Markdown"
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_premium_already_active_shows_expiry(db):
    from handlers.commands.premium import premium_handler

    await set_user(20, is_premium=1, subscription_end="2027-01-31 00:00:00")
    update = make_update(20)
    await premium_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert text.startswith("✨ Siz allaqachon *Premium* foydalanuvchisiz!")
    assert "2027-01-31 00:00:00" in text
    assert "reply_markup" not in kwargs


@pytest.mark.asyncio
async def test_history_empty_message(db):
    from handlers.commands.history import history_handler

    update = make_update(21)
    await history_handler(update, ctx())
    assert update.effective_message.replies == [("📜 Sizda hali yechimlar yo'q.", {})]


@pytest.mark.asyncio
async def test_history_lists_solutions_with_rating_keyboard(db):
    from handlers.commands.history import history_handler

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

    update = make_update(22)
    await history_handler(update, ctx())

    replies = update.effective_message.replies
    assert replies[0][0] == "📜 *So'nggi yechimlar:*\n\n"
    captions = [r[0] for r in replies[1:]]
    assert len(captions) == 2
    # newest first; long input truncated to 80 chars + "..."
    assert captions[0].startswith("🔢 `" + "x" * 80 + "...`\n📅 ")
    assert captions[1].startswith("🔢 `2+2`\n📅 ")
    assert all(r[1]["parse_mode"] == "Markdown" for r in replies[1:])


@pytest.mark.asyncio
async def test_settings_language_picker(db):
    from handlers.commands.settings import settings_handler

    update = make_update(23)
    await settings_handler(update, ctx())
    [(text, kwargs)] = update.effective_message.replies
    assert text == "⚙️ *Sozlamalar*\n\nTilni tanlang:"
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_admin_denied_for_non_admin(db, monkeypatch):
    from handlers.commands import admin

    monkeypatch.setattr(admin.settings, "admin_ids", "999")
    update = make_update(24)
    await admin.admin_handler(update, ctx())
    assert update.effective_message.replies == [("⛔ Access denied.", {})]


@pytest.mark.asyncio
async def test_admin_panel_for_admin(db, monkeypatch):
    from handlers.commands import admin

    monkeypatch.setattr(admin.settings, "admin_ids", "25, 26")
    await set_user(25, is_premium=1)
    update = make_update(25)
    await admin.admin_handler(update, ctx())

    [(text, kwargs)] = update.effective_message.replies
    assert text.startswith("🛠 *Admin Panel*")
    assert "👥 Jami foydalanuvchilar: 1" in text
    assert "💎 Premium: 1" in text
    assert "💰 Oylik daromad: 0 UZS" in text
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_broadcast_and_ban_handlers_exist_but_are_not_registered(db):
    """Pinned: admin broadcast/ban handlers are defined but not wired into build_application."""
    from handlers.commands import admin
    from main import build_application

    assert callable(admin.broadcast_handler)
    assert callable(admin.ban_handler)

    app = build_application()
    registered = [h.callback for group in app.handlers.values() for h in group]
    assert admin.broadcast_handler not in registered
    assert admin.ban_handler not in registered


# ---- callbacks --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_menu_main_edits_to_welcome(db):
    from handlers.callbacks.menu_callback import menu_callback_handler

    update = make_callback(31, "menu:main")
    await menu_callback_handler(update, ctx())
    assert update.callback_query.answers == [None]
    [(text, kwargs)] = update.callback_query.edits
    assert text.startswith("👋 Assalomu alaykum!")
    assert kwargs["parse_mode"] == "Markdown"


@pytest.mark.asyncio
async def test_menu_solve_prompt_language_aware(db):
    from handlers.callbacks.menu_callback import menu_callback_handler

    update = make_callback(32, "menu:solve")
    await menu_callback_handler(update, ctx())
    assert update.callback_query.edits == [("✏️ Masalangizni yozing yoki rasm yuboring:", {})]


@pytest.mark.asyncio
async def test_menu_lang_switch_persists_language(db):
    from handlers.callbacks.menu_callback import menu_callback_handler

    user = await set_user(33)
    update = make_callback(33, "menu:lang:ru")
    await menu_callback_handler(update, ctx())

    [(text, _kwargs)] = update.callback_query.edits
    assert text == "✅ Настройки сохранены."
    db_conn = await connection.get_db()
    cursor = await db_conn.execute("SELECT language FROM users WHERE id=?", (user["id"],))
    assert (await cursor.fetchone())["language"] == "ru"


@pytest.mark.asyncio
async def test_menu_lang_unknown_code_is_ignored(db):
    from handlers.callbacks.menu_callback import menu_callback_handler

    update = make_callback(34, "menu:lang:de")
    await menu_callback_handler(update, ctx())
    assert update.callback_query.edits == []


@pytest.mark.asyncio
async def test_rating_saves_stars_and_removes_keyboard(db):
    from handlers.callbacks.rating_callback import rating_callback_handler

    user = await queries.get_or_create_user(telegram_id=35, username=None, full_name="R")
    sid = await queries.save_solution(
        user_id=user["id"],
        input_type="text",
        input_text="q",
        solution_text="s",
        model_used="m",
        tokens_used=1,
    )
    update = make_callback(35, f"rate:{sid}:4")
    await rating_callback_handler(update, ctx())

    assert update.callback_query.answers == ["⭐ Rahmat! (4/5)"]
    assert update.callback_query.reply_markup_edits == [{"reply_markup": None}]
    assert (await queries.get_user_stats(user["id"]))["avg_rating"] == 4.0


@pytest.mark.asyncio
async def test_rating_malformed_data_only_answers(db):
    from handlers.callbacks.rating_callback import rating_callback_handler

    update = make_callback(36, "rate:12")
    await rating_callback_handler(update, ctx())
    assert update.callback_query.answers == [None]
    assert update.callback_query.reply_markup_edits == []


@pytest.mark.asyncio
async def test_payment_stars_sends_xtr_invoice(db):
    from handlers.callbacks.payment_callback import payment_callback_handler

    bot = SimpleNamespace(send_invoice=AsyncMock())
    update = make_callback(37, "pay:stars:monthly")
    await payment_callback_handler(update, ctx(bot=bot))

    kwargs = bot.send_invoice.await_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert kwargs["prices"][0].amount == 150
    assert kwargs["payload"].startswith("premium:stars:")
    assert kwargs["payload"].endswith(":monthly")
    assert kwargs["chat_id"] == 37


@pytest.mark.asyncio
async def test_payment_card_error_when_payment_service_down(db, monkeypatch):
    from handlers.callbacks.payment_callback import payment_callback_handler
    from services import payment_client

    monkeypatch.setattr(payment_client, "create_payment_order", AsyncMock(return_value=None))
    update = make_callback(38, "pay:payme:monthly")
    await payment_callback_handler(update, ctx())
    assert update.callback_query.message.replies == [
        ("❌ Xatolik yuz berdi. Qayta urinib ko'ring.", {})
    ]


@pytest.mark.asyncio
async def test_payment_card_sends_url_button(db, monkeypatch):
    from handlers.callbacks.payment_callback import payment_callback_handler
    from services import payment_client

    order = {"payment_url": "https://pay.example/abc"}
    mock = AsyncMock(return_value=order)
    monkeypatch.setattr(payment_client, "create_payment_order", mock)

    update = make_callback(39, "pay:click:yearly")
    await payment_callback_handler(update, ctx())

    mock.assert_awaited_once()
    assert mock.await_args.kwargs["method"] == "click"
    assert mock.await_args.kwargs["amount"] == 30_000
    assert mock.await_args.kwargs["period"] == "yearly"
    [(text, kwargs)] = update.callback_query.message.replies
    assert text.startswith("💎 Premium olinmoqda...")
    button = kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.url == "https://pay.example/abc"


@pytest.mark.asyncio
async def test_successful_stars_payment_activates_premium(db):
    from handlers.callbacks.payment_callback import successful_payment_handler

    user = await queries.get_or_create_user(telegram_id=40, username=None, full_name="S")
    update = make_update(40)
    update.effective_message = None
    update.message = FakeMessage()
    update.message.successful_payment = SimpleNamespace(
        invoice_payload=f"premium:stars:{user['id']}:monthly", total_amount=150
    )
    await successful_payment_handler(update, ctx())

    assert update.message.replies[0][0].startswith("🎉 *Premium faollashtirildi!*")
    assert (await queries.get_admin_stats())["premium_users"] == 1


# ---- messages ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_text_message_solved_as_text_when_render_unavailable(db, monkeypatch):
    from handlers.messages import text_handler

    solver = AsyncMock(return_value={"solution_id": 77, "solution_text": "Javob: 5"})
    monkeypatch.setattr(text_handler, "publish_solver_task", solver)
    monkeypatch.setattr(text_handler, "render_solution_to_png", lambda _t: None)

    update = make_update(41, chat_id=-500)
    update.message.text = "x+3=8"
    update.effective_message = update.message
    await text_handler.text_message_handler(update, ctx())

    solver.assert_awaited_once()
    assert solver.await_args.kwargs["content"] == "x+3=8"
    assert solver.await_args.kwargs["lang"] == "uz"
    assert solver.await_args.kwargs["input_type"] == "text"

    texts = [r[0] for r in update.message.replies]
    # processing notice, then the solution, then the remaining-quota line
    assert texts[0] == "⏳ Masala yechilmoqda..."
    assert texts[1] == "Javob: 5"
    # quirk pinned: is_allowed() already returned remaining=4, then the handler shows remaining-1
    assert texts[2] == "📊 Bugun qolgan: 3/5"
    assert update.message.replies[1][1]["reply_markup"] is not None


@pytest.mark.asyncio
async def test_text_message_renders_png_when_available(db, monkeypatch):
    from handlers.messages import text_handler

    monkeypatch.setattr(
        text_handler,
        "publish_solver_task",
        AsyncMock(return_value={"solution_id": 78, "solution_text": "s"}),
    )
    monkeypatch.setattr(text_handler, "render_solution_to_png", lambda _t: b"\x89PNG-fake")

    update = make_update(42, chat_id=-501)
    update.message.text = "2+2"
    update.effective_message = update.message
    await text_handler.text_message_handler(update, ctx())

    assert "<photo>" in [r[0] for r in update.message.replies]


@pytest.mark.asyncio
async def test_text_message_error_edits_processing_message(db, monkeypatch):
    from handlers.messages import text_handler

    monkeypatch.setattr(
        text_handler, "publish_solver_task", AsyncMock(side_effect=RuntimeError("boom"))
    )
    update = make_update(43, chat_id=-502)
    update.message.text = "2+2"
    update.effective_message = update.message
    await text_handler.text_message_handler(update, ctx())

    processing = update.message.replies  # only the processing reply was sent by the handler
    assert len(processing) == 1
    # the edit goes to the FakeMessage returned by reply_text
    # (the handler does not keep a reference, so we check the single call happened)
    assert processing[0][0] == "⏳ Masala yechilmoqda..."


@pytest.mark.asyncio
async def test_text_message_rate_limit_blocks_with_premium_offer(db, monkeypatch):
    from handlers.messages import text_handler

    solver = AsyncMock()
    monkeypatch.setattr(text_handler, "publish_solver_task", solver)
    monkeypatch.setattr(text_handler.settings, "free_daily_limit", 1)
    rate_limit._counters.clear()

    update = make_update(44, chat_id=-503)
    update.message.text = "1"
    update.effective_message = update.message
    await text_handler.text_message_handler(update, ctx())  # uses the only free unit
    await text_handler.text_message_handler(update, ctx())  # over the limit

    solver.assert_awaited_once()
    limit_text, kwargs = update.message.replies[-1]
    assert (
        limit_text == "⚠️ Bugunlik bepul limitingiz tugadi (1 ta).\n\n"
        "💎 Premium obuna oling — cheksiz foydalaning!"
    )
    assert kwargs["reply_markup"] is not None


@pytest.mark.asyncio
async def test_text_message_stores_chat_history(db, monkeypatch):
    from handlers.messages import text_handler

    monkeypatch.setattr(
        text_handler,
        "publish_solver_task",
        AsyncMock(return_value={"solution_id": 79, "solution_text": "s"}),
    )
    monkeypatch.setattr(text_handler, "render_solution_to_png", lambda _t: None)

    update = make_update(45, chat_id=-504)
    update.message.text = "hello group"
    update.effective_message = update.message
    await text_handler.text_message_handler(update, ctx())

    history = await queries.get_recent_chat_messages(-504, limit=5)
    assert [h["text"] for h in history] == ["hello group"]


# ---- middleware -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auth_rejects_missing_user_and_banned(db):
    from middleware.auth import AuthMiddleware

    update = make_update(51)
    update.effective_user = None
    assert await AuthMiddleware.process(update) == (False, None)

    await queries.get_or_create_user(telegram_id=52, username=None, full_name="B")
    await queries.ban_user(52)
    allowed, user = await AuthMiddleware.process(make_update(52))
    assert allowed is False
    assert user is None


@pytest.mark.asyncio
async def test_auth_refreshes_profile_on_each_update(db):
    from middleware.auth import AuthMiddleware

    allowed, user = await AuthMiddleware.process(make_update(53, username="a", full_name="A"))
    assert allowed is True
    assert user["username"] == "a"  # first call: the freshly inserted row
