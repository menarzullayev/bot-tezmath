"""Command handlers: /start /help /profile /premium /history /settings and the admin panel."""

import logging
from typing import Any

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from tezmath_gateway.modules.premium.domain.ports import PREMIUM_PRICE_UZS
from tezmath_gateway.presentation.auth import authorize_user
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.i18n import t
from tezmath_gateway.presentation.keyboards import (
    language_keyboard,
    main_menu_keyboard,
    premium_keyboard,
    rating_keyboard,
)
from tezmath_gateway.shared.config import get_settings

logger = logging.getLogger(__name__)

router = Router(name="commands")

HISTORY_PAGE_SIZE = 5


def _is_admin(telegram_id: int) -> bool:
    return telegram_id in get_settings().admin_id_list


async def send_welcome(target: Message, user: dict[str, Any]) -> None:
    lang = user.get("language", "uz")
    await target.reply(
        t(lang, "welcome"), reply_markup=main_menu_keyboard(lang), parse_mode="Markdown"
    )


async def send_help(target: Message, user: dict[str, Any]) -> None:
    lang = user.get("language", "uz")
    await target.reply(t(lang, "help"), parse_mode="Markdown")


async def send_profile(target: Message, user: dict[str, Any], container: Container) -> None:
    settings = get_settings()
    lang = user.get("language", "uz")
    is_premium = user.get("is_premium", False)

    stats = await container.solutions.user_stats(user["id"])
    _, remaining = await container.limiter.is_allowed(user["telegram_id"], is_premium)

    if lang == "uz":
        text = (
            f"👤 *Profilingiz*\n\n"
            f"🆔 ID: `{user['telegram_id']}`\n"
            f"👤 Ism: {user.get('full_name', '—')}\n"
            f"💎 Tur: {'Premium ✨' if is_premium else 'Bepul'}\n\n"
            f"📊 *Statistika:*\n"
            f"✅ Jami yechimlar: {stats['total_solutions']}\n"
            f"⭐ O'rtacha reyting: {stats['avg_rating']:.1f}\n"
            f"📅 Bugun qolgan: {remaining}/{settings.free_daily_limit}\n\n"
            f"📅 Ro'yxatdan o'tgan: {stats['joined_at']}"
        )
    else:
        text = (
            f"👤 *Ваш профиль*\n\n"
            f"🆔 ID: `{user['telegram_id']}`\n"
            f"👤 Имя: {user.get('full_name', '—')}\n"
            f"💎 Тип: {'Premium ✨' if is_premium else 'Бесплатный'}\n\n"
            f"📊 *Статистика:*\n"
            f"✅ Всего решений: {stats['total_solutions']}\n"
            f"⭐ Средний рейтинг: {stats['avg_rating']:.1f}\n"
            f"📅 Осталось сегодня: {remaining}/{settings.free_daily_limit}\n\n"
            f"📅 Дата регистрации: {stats['joined_at']}"
        )
    await target.reply(text, parse_mode="Markdown")


async def send_premium(target: Message, user: dict[str, Any]) -> None:
    lang = user.get("language", "uz")
    is_premium = user.get("is_premium", False)

    if is_premium:
        sub_end = user.get("subscription_end", "—")
        if lang == "uz":
            text = f"✨ Siz allaqachon *Premium* foydalanuvchisiz!\n\n📅 Muddati: {sub_end}"
        else:
            text = f"✨ Вы уже *Premium* пользователь!\n\n📅 Истекает: {sub_end}"
        await target.reply(text, parse_mode="Markdown")
        return

    if lang == "uz":
        text = (
            f"💎 *TezMath Premium*\n\n"
            f"✅ Cheksiz masalalar yechish\n"
            f"✅ Tezkor javob (1 soniya)\n"
            f"✅ Rasm orqali masala yuborish\n"
            f"✅ Yechim tarixi (1 yillik)\n"
            f"✅ LaTeX render qilingan yechimlar\n\n"
            f"💰 Narx: *{PREMIUM_PRICE_UZS:,} UZS/oy*\n\n"
            f"To'lov usulini tanlang:"
        )
    else:
        text = (
            f"💎 *TezMath Premium*\n\n"
            f"✅ Неограниченное решение задач\n"
            f"✅ Быстрый ответ (1 секунда)\n"
            f"✅ Отправка фото задач\n"
            f"✅ История решений (1 год)\n"
            f"✅ Решения с LaTeX рендерингом\n\n"
            f"💰 Цена: *{PREMIUM_PRICE_UZS:,} UZS/мес*\n\n"
            f"Выберите способ оплаты:"
        )
    await target.reply(text, parse_mode="Markdown", reply_markup=premium_keyboard(lang))


async def send_history(target: Message, user: dict[str, Any], container: Container) -> None:
    lang = user.get("language", "uz")
    solutions = await container.solutions.history(user["id"], HISTORY_PAGE_SIZE)

    if not solutions:
        msg = "📜 Sizda hali yechimlar yo'q." if lang == "uz" else "📜 У вас ещё нет решений."
        await target.reply(msg)
        return

    header = "📜 *So'nggi yechimlar:*\n\n" if lang == "uz" else "📜 *Последние решения:*\n\n"
    await target.reply(header, parse_mode="Markdown")

    for sol in solutions:
        preview = (
            sol["input_text"][:80] + "..." if len(sol["input_text"]) > 80 else sol["input_text"]
        )
        created = sol["created_at"].strftime("%d.%m.%Y %H:%M")
        caption = f"🔢 `{preview}`\n📅 {created}"
        await target.reply(caption, reply_markup=rating_keyboard(sol["id"]), parse_mode="Markdown")


@router.message(Command("start"))
async def start_handler(message: Message, command: CommandObject, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    parts = command.args.split() if command.args else []
    ref_code = parts[0] if parts else None
    if ref_code:
        await container.users.apply_referral(user["id"], ref_code)

    await send_welcome(message, user)


@router.message(Command("help"))
async def help_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return
    await send_help(message, user)


@router.message(Command("profile"))
async def profile_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return
    await send_profile(message, user, container)


@router.message(Command("premium"))
async def premium_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return
    await send_premium(message, user)


@router.message(Command("history"))
async def history_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return
    await send_history(message, user, container)


@router.message(Command("settings"))
async def settings_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return
    lang = user.get("language", "uz")
    msg = "⚙️ *Sozlamalar*\n\nTilni tanlang:" if lang == "uz" else "⚙️ *Настройки*\n\nВыберите язык:"
    await message.reply(msg, parse_mode="Markdown", reply_markup=language_keyboard())


@router.message(Command("admin"))
async def admin_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        await message.reply("⛔ Access denied.")
        return

    stats = await container.admin_stats.stats()
    text = (
        f"🛠 *Admin Panel*\n\n"
        f"👥 Jami foydalanuvchilar: {stats['total_users']}\n"
        f"💎 Premium: {stats['premium_users']}\n"
        f"📊 Bugungi yechimlar: {stats['today_solutions']}\n"
        f"📊 Jami yechimlar: {stats['total_solutions']}\n"
        f"💰 Oylik daromad: {stats['monthly_revenue']:,} UZS\n\n"
        f"📈 Yangi foydalanuvchilar (7 kun): {stats['new_users_7d']}"
    )
    await message.reply(text, parse_mode="Markdown")


# NOT REGISTERED: kept as before (registered emas, qaror kerak). The owner decides whether
# these admin commands are wired or removed. Do not add them to the router without that decision.
async def broadcast_handler(message: Message, command: CommandObject, container: Container) -> None:
    """Admin-only: /broadcast <message>"""
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        return

    if not command.args:
        await message.reply("Usage: /broadcast <message>")
        return

    job_id = await container.broadcaster.publish(command.args)
    await message.reply(f"✅ Broadcast queued: job_id={job_id}")


async def ban_handler(message: Message, command: CommandObject, container: Container) -> None:
    """Admin-only: /ban <telegram_id>"""
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        return

    if not command.args:
        await message.reply("Usage: /ban <telegram_id>")
        return

    try:
        target_id = int(command.args.split()[0])
    except ValueError:
        await message.reply("❌ Invalid telegram_id")
        return

    await container.users.ban(target_id)
    await message.reply(f"✅ User {target_id} banned.")
    logger.warning(f"Admin {user['telegram_id']} banned user {target_id}")
