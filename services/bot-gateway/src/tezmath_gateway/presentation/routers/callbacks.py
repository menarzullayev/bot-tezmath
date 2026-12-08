"""Inline-button handlers: menu:*, pay:* and rate:*."""

import logging
from contextlib import suppress
from typing import Any

from aiogram import F, Router
from aiogram.types import (
    CallbackQuery,
    InaccessibleMessage,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
)

from tezmath_gateway.modules.premium.domain.ports import PREMIUM_PRICE_UZS
from tezmath_gateway.presentation.auth import authorize_user
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.i18n import t
from tezmath_gateway.presentation.keyboards import language_keyboard, main_menu_keyboard
from tezmath_gateway.presentation.routers.commands import send_history, send_premium, send_profile

logger = logging.getLogger(__name__)

router = Router(name="callbacks")


def _message_of(callback: CallbackQuery) -> Message | None:
    if callback.message is None or isinstance(callback.message, InaccessibleMessage):
        return None
    return callback.message


@router.callback_query(F.data.startswith("menu:"))
async def menu_callback_handler(callback: CallbackQuery, container: Container) -> None:
    await callback.answer()

    user = await authorize_user(container, callback.from_user)
    message = _message_of(callback)
    if user is None or message is None:
        return

    lang = user.get("language", "uz")
    action = (callback.data or "").split(":", 1)[1]  # "menu:<action>"

    if action == "main":
        await message.edit_text(
            t(lang, "welcome"), reply_markup=main_menu_keyboard(lang), parse_mode="Markdown"
        )

    elif action == "solve":
        msg = (
            "✏️ Masalangizni yozing yoki rasm yuboring:"
            if lang == "uz"
            else "✏️ Напишите задачу или отправьте фото:"
        )
        await message.edit_text(msg)

    elif action == "profile":
        await send_profile(message, user, container)

    elif action == "premium":
        await send_premium(message, user)

    elif action == "history":
        await send_history(message, user, container)

    elif action == "settings":
        msg = (
            "⚙️ *Sozlamalar*\n\nTilni tanlang:"
            if lang == "uz"
            else "⚙️ *Настройки*\n\nВыберите язык:"
        )
        await message.edit_text(msg, parse_mode="Markdown", reply_markup=language_keyboard())

    elif action.startswith("lang:"):
        new_lang = action.split(":")[1]
        if new_lang in ("uz", "ru"):
            await container.users.set_language(user["id"], new_lang)
            await message.edit_text(
                t(new_lang, "settings_saved"), reply_markup=main_menu_keyboard(new_lang)
            )


@router.callback_query(F.data.startswith("rate:"))
async def rating_callback_handler(callback: CallbackQuery, container: Container) -> None:
    user = await authorize_user(container, callback.from_user)
    if user is None:
        await callback.answer()
        return

    # callback_data format: "rate:<solution_id>:<stars>"
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return

    solution_id = int(parts[1])
    stars = int(parts[2])
    await container.solutions.rate(solution_id, user["id"], stars)

    lang = user.get("language", "uz")
    msg = f"⭐ {'Rahmat!' if lang == 'uz' else 'Спасибо!'} ({stars}/5)"
    await callback.answer(msg)

    message = _message_of(callback)
    if message is not None:
        with suppress(Exception):  # legacy: the keyboard may already be gone
            await message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith("pay:"))
async def payment_callback_handler(callback: CallbackQuery, container: Container) -> None:
    await callback.answer()

    user = await authorize_user(container, callback.from_user)
    if user is None:
        return

    # callback_data format: "pay:<method>:<period>"
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        return

    method, period = parts[1], parts[2]  # payme | click | stars ; monthly | yearly
    lang = user.get("language", "uz")
    message = _message_of(callback)
    if message is None:
        return

    if method == "stars":
        await _handle_stars_payment(callback, message, user, lang, period)
    elif method in ("payme", "click"):
        await _handle_card_payment(message, container, user, lang, method, period)


async def _handle_stars_payment(
    callback: CallbackQuery, message: Message, user: dict[str, Any], lang: str, period: str
) -> None:
    title = "TezMath Premium (1 oy)" if lang == "uz" else "TezMath Premium (1 мес)"
    description = (
        "Cheksiz masala yechish, tez javob, LaTeX render"
        if lang == "uz"
        else "Безлимитные задачи, быстрые ответы, LaTeX рендеринг"
    )
    prices = [LabeledPrice(label="Premium", amount=150)]  # Telegram Stars

    try:
        bot = callback.bot
        if bot is None:
            raise RuntimeError("no bot bound to the callback")
        await bot.send_invoice(
            chat_id=message.chat.id,
            title=title,
            description=description,
            payload=f"premium:stars:{user['id']}:{period}",
            provider_token="",  # empty for Telegram Stars
            currency="XTR",
            prices=prices,
        )
    except Exception as e:
        logger.error(f"Stars invoice error for user {user['telegram_id']}: {e}")
        await message.reply(t(lang, "error"))


async def _handle_card_payment(
    message: Message,
    container: Container,
    user: dict[str, Any],
    lang: str,
    method: str,
    period: str,
) -> None:
    order = await container.payments.create_order(
        user_id=user["id"],
        method=method,
        amount=PREMIUM_PRICE_UZS,
        period=period,
    )

    if not order:
        await message.reply(t(lang, "error"))
        return

    label = "💳 To'lov sahifasi" if lang == "uz" else "💳 Страница оплаты"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, url=order["payment_url"])]]
    )
    msg = (
        "💎 Premium olinmoqda...\n\n🔗 To'lov havolasi tayyor.\n⏱ Muddat: 15 daqiqa"
        if lang == "uz"
        else "💎 Оформление Premium...\n\n🔗 Ссылка на оплату готова.\n⏱ Действует: 15 минут"
    )
    await message.reply(msg, reply_markup=kb)
