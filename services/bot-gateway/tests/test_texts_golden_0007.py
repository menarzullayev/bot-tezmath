"""Golden output of every user-facing text the bot sends (standard 0007, Fluent move).

Each scenario records what the user would see: the text, parse_mode, reply markup (buttons with
their callback data or URL), invoice fields and callback answers. The file in fixtures/ was
recorded before the texts moved to Fluent; the move must not change a byte of it.
Regenerate only with REGENERATE_TEXTS_GOLDEN=1, and only with a reason written in the PR.
"""

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-FOR-GOLDEN")
os.environ.setdefault("ANTHROPIC_API_KEY", "fake")

from test_handlers_characterization import (
    FakeCallback,
    FakeMessage,
    FakePayments,
    make_container,
    make_message,
    set_user,
    tg_user,
)
from tezmath_gateway.presentation.keyboards import (
    language_keyboard,
    main_menu_keyboard,
    premium_keyboard,
    rating_keyboard,
)

GOLDEN_PATH = Path(__file__).parent / "fixtures" / "texts_golden.json"
LANGS = ["uz", "ru", "en"]  # en: not supported, falls back to uz everywhere
NAMES = ["Ali", "A*_{<b>&", ""]  # plain, Markdown-breaking, empty
BIG = 12345


def _kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in sorted(kwargs.items()):
        if hasattr(value, "model_dump"):
            out[key] = value.model_dump(exclude_none=True, mode="json")
        elif value is None or isinstance(value, (str, int, float, bool)):
            out[key] = value
        else:
            out[key] = repr(value)
    return out


def _record_message(msg: FakeMessage) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for text, kwargs in msg.replies:
        rows.append(["reply", str(text), _kwargs(kwargs)])
    for text, kwargs in msg.edits:
        rows.append(["edit", str(text), _kwargs(kwargs)])
    return rows


class FakeSolutions:
    def __init__(
        self, stats: dict[str, Any] | None = None, history: list[dict[str, Any]] | None = None
    ):
        self.stats = stats or {
            "total_solutions": BIG,
            "avg_rating": 4.25,
            "joined_at": "01.02.2026",
        }
        self._history = history or []

    async def user_stats(self, user_id: int) -> dict[str, Any]:
        return self.stats

    async def history(self, user_id: int, limit: int) -> list[dict[str, Any]]:
        return self._history

    async def rate(self, solution_id: int, user_id: int, stars: int) -> None:
        return None


class FakeLimiter:
    def __init__(self, remaining: int) -> None:
        self.remaining = remaining

    async def is_allowed(self, user_id: int, is_premium: bool) -> tuple[bool, int]:
        return True, 999999 if is_premium else self.remaining


class FakeBot:
    def __init__(self) -> None:
        self.invoices: list[dict[str, Any]] = []

    async def send_invoice(self, **kwargs: Any) -> None:
        self.invoices.append(kwargs)


def _user_row(lang: str, name: str, premium: bool = False) -> dict[str, Any]:
    return {
        "id": 1,
        "telegram_id": 777001,
        "language": lang,
        "full_name": name,
        "is_premium": premium,
        "subscription_end": "15.03.2027" if premium else None,
    }


async def _scenarios() -> dict[str, Any]:
    """Runs every scenario through the real handlers and returns the recorded outputs."""
    from tezmath_gateway.presentation.routers import callbacks, commands

    out: dict[str, Any] = {}

    # keyboards: every language, with the callback data that must not change
    for lang in LANGS:
        out[f"kb|main_menu|{lang}"] = _kwargs(
            {"markup": main_menu_keyboard(lang).model_dump(mode="json")}
        )
        out[f"kb|premium|{lang}"] = _kwargs(
            {"markup": premium_keyboard(lang).model_dump(mode="json")}
        )
    out["kb|rating|7"] = _kwargs({"markup": rating_keyboard(7).model_dump(mode="json")})
    out["kb|language"] = _kwargs({"markup": language_keyboard().model_dump(mode="json")})

    # the plain send_* functions: welcome, help, profile, premium, history
    for lang in LANGS:
        for name in NAMES:
            for premium in (False, True):
                user = _user_row(lang, name, premium)
                container = make_container(
                    solutions=FakeSolutions(), limiter=FakeLimiter(remaining=BIG)
                )
                msg = make_message(777001)
                await commands.send_profile(msg, user, container)
                out[f"profile|{lang}|{name!r}|premium={premium}"] = _record_message(msg)
                msg = make_message(777001)
                await commands.send_premium(msg, user)
                out[f"premium|{lang}|{name!r}|premium={premium}"] = _record_message(msg)
        msg = make_message(777001)
        await commands.send_welcome(msg, _user_row(lang, "x"))
        out[f"welcome|{lang}"] = _record_message(msg)
        msg = make_message(777001)
        await commands.send_help(msg, _user_row(lang, "x"))
        out[f"help|{lang}"] = _record_message(msg)

    # history: empty, and one entry with Markdown characters and a long input
    for lang in LANGS:
        msg = make_message(777001)
        await commands.send_history(
            msg, _user_row(lang, "x"), make_container(solutions=FakeSolutions())
        )
        out[f"history|{lang}|empty"] = _record_message(msg)
        rows = [
            {
                "id": 9,
                "input_text": "x*_{<y>}" * 15,
                "created_at": dt.datetime(2026, 12, 10, 14, 5, tzinfo=dt.UTC),
            }
        ]
        msg = make_message(777001)
        await commands.send_history(
            msg, _user_row(lang, "x"), make_container(solutions=FakeSolutions(history=rows))
        )
        out[f"history|{lang}|one"] = _record_message(msg)

    # callbacks: menu actions, rating, payment (stars invoice, card link)
    for lang in LANGS:
        await set_user(777001, language=lang)
        for action in ["main", "solve", "settings", "lang:uz", "lang:ru", "unknown"]:
            msg = make_message(777001)
            cb = FakeCallback(f"menu:{action}", msg, tg_user(777001), bot=FakeBot())
            container = make_container(
                solutions=FakeSolutions(), limiter=FakeLimiter(remaining=BIG)
            )
            await callbacks.menu_callback_handler(cb, container)
            out[f"menu|{lang}|{action}"] = {"answers": cb.answers, "message": _record_message(msg)}

    for lang in LANGS:
        await set_user(777001, language=lang)
        cb = FakeCallback("rate:7:4", make_message(777001), tg_user(777001))
        await callbacks.rating_callback_handler(cb, make_container(solutions=FakeSolutions()))
        out[f"rating|{lang}"] = {"answers": cb.answers}

        bot = FakeBot()
        msg = make_message(777001, bot=bot)
        cb = FakeCallback("pay:stars:monthly", msg, tg_user(777001), bot=bot)
        await callbacks.payment_callback_handler(cb, make_container(solutions=FakeSolutions()))
        out[f"pay|stars|{lang}"] = {"invoices": [_kwargs(inv) for inv in bot.invoices]}

        msg = make_message(777001)
        cb = FakeCallback("pay:payme:yearly", msg, tg_user(777001))
        container = make_container(
            solutions=FakeSolutions(),
            payments=FakePayments(order={"payment_url": "https://pay.example/order-1"}),
        )
        await callbacks.payment_callback_handler(cb, container)
        out[f"pay|payme|{lang}"] = _record_message(msg)

        msg = make_message(777001)
        cb = FakeCallback("pay:click:monthly", msg, tg_user(777001))
        await callbacks.payment_callback_handler(
            cb, make_container(solutions=FakeSolutions(), payments=FakePayments(order=None))
        )
        out[f"pay|click-error|{lang}"] = _record_message(msg)

    # admin, broadcast, ban and the Stars success message (admin-only and payment texts)
    from types import SimpleNamespace

    from tezmath_gateway.presentation.routers import commands as cmd
    from tezmath_gateway.presentation.routers import payments

    class FakeAdminStats:
        async def stats(self) -> dict[str, Any]:
            return {
                "total_users": BIG,
                "premium_users": 999,
                "today_solutions": 42,
                "total_solutions": BIG * 1000,
                "monthly_revenue": 12345678,
                "new_users_7d": 7,
            }

    class FakeBroadcaster:
        async def publish(self, text: str) -> str:
            return "job-7"

    class FakePremium:
        async def activate(self, *args: Any, **kwargs: Any) -> None:
            return None

    original_is_admin = cmd._is_admin
    cmd._is_admin = lambda telegram_id: True  # the admin path is what is recorded here
    try:
        for lang in LANGS:
            await set_user(777001, language=lang)
            msg = make_message(777001)
            await cmd.admin_handler(msg, make_container(admin_stats=FakeAdminStats()))
            out[f"admin|{lang}"] = _record_message(msg)
            for args in (None, "hello there", "12"):
                msg = make_message(777001)
                cmd_args = None if args is None else args
                command = SimpleNamespace(args=cmd_args)
                await cmd.broadcast_handler(
                    msg, command, make_container(broadcaster=FakeBroadcaster())
                )
                out[f"broadcast|{lang}|{args!r}"] = _record_message(msg)
            for args in (None, "abc", "777002 extra"):
                msg = make_message(777001)
                await cmd.ban_handler(msg, SimpleNamespace(args=args), make_container())
                out[f"ban|{lang}|{args!r}"] = _record_message(msg)
            msg = make_message(777001)
            msg.successful_payment = SimpleNamespace(total_amount=150)
            await payments.successful_payment_handler(msg, make_container(premium=FakePremium()))
            out[f"stars-success|{lang}"] = _record_message(msg)
    finally:
        cmd._is_admin = original_is_admin
    return out


def _serialise(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)


@pytest.mark.asyncio
async def test_user_texts_match_the_golden_record(db: str) -> None:
    actual = await _scenarios()
    if os.environ.get("REGENERATE_TEXTS_GOLDEN") == "1":
        GOLDEN_PATH.write_text(_serialise(actual), encoding="utf-8", newline="\n")
        pytest.skip("golden regenerated")
    expected = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert sorted(actual) == sorted(expected)
    differing = [key for key in expected if actual[key] != expected[key]]
    assert differing == []
