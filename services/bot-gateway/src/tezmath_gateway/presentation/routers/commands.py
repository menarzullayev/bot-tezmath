"""Command handlers: /start /help /profile /premium /history /settings and the admin panel."""

import logging
from typing import Any

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from tezmath_gateway.modules.premium.domain.ports import PREMIUM_PRICE_UZS
from tezmath_gateway.presentation.auth import authorize_user
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.i18n import t, ui_lang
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

    ui = ui_lang(lang)
    text = t(
        ui,
        "profile_text",
        telegram_id=user["telegram_id"],
        name=user.get("full_name", "—"),
        tier=t(ui, "tier_premium") if is_premium else t(ui, "tier_free"),
        total=stats["total_solutions"],
        avg=f"{stats['avg_rating']:.1f}",
        remaining=remaining,
        limit=settings.free_daily_limit,
        joined=stats["joined_at"],
    )
    await target.reply(text, parse_mode="Markdown")


async def send_premium(target: Message, user: dict[str, Any]) -> None:
    lang = user.get("language", "uz")
    is_premium = user.get("is_premium", False)
    ui = ui_lang(lang)

    if is_premium:
        sub_end = user.get("subscription_end", "—")
        await target.reply(t(ui, "premium_active", sub_end=sub_end), parse_mode="Markdown")
        return

    text = t(ui, "premium_offer", price=f"{PREMIUM_PRICE_UZS:,}")
    await target.reply(text, parse_mode="Markdown", reply_markup=premium_keyboard(lang))


async def send_history(target: Message, user: dict[str, Any], container: Container) -> None:
    lang = user.get("language", "uz")
    solutions = await container.solutions.history(user["id"], HISTORY_PAGE_SIZE)
    ui = ui_lang(lang)

    if not solutions:
        await target.reply(t(ui, "history_empty"))
        return

    # the blank line after the header is layout, not text
    await target.reply(t(ui, "history_header") + "\n\n", parse_mode="Markdown")

    for sol in solutions:
        preview = (
            sol["input_text"][:80] + "..." if len(sol["input_text"]) > 80 else sol["input_text"]
        )
        created = sol["created_at"].strftime("%d.%m.%Y %H:%M")
        caption = t(ui, "history_item", preview=preview, created=created)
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
    await message.reply(
        t(ui_lang(lang), "settings_prompt"), parse_mode="Markdown", reply_markup=language_keyboard()
    )


@router.message(Command("admin"))
async def admin_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        await message.reply(t("uz", "admin_denied"))
        return

    stats = await container.admin_stats.stats()
    text = t(
        "uz",
        "admin_panel",
        total_users=stats["total_users"],
        premium_users=stats["premium_users"],
        today_solutions=stats["today_solutions"],
        total_solutions=stats["total_solutions"],
        revenue=f"{stats['monthly_revenue']:,}",
        new_users=stats["new_users_7d"],
    )
    await message.reply(text, parse_mode="Markdown")


@router.message(Command("broadcast"))
async def broadcast_handler(message: Message, command: CommandObject, container: Container) -> None:
    """Admin-only: /broadcast <message>"""
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        return

    if not command.args:
        await message.reply(t("uz", "usage_broadcast"))
        return

    job_id = await container.broadcaster.publish(command.args)
    await message.reply(t("uz", "broadcast_queued", job_id=job_id))


@router.message(Command("ban"))
async def ban_handler(message: Message, command: CommandObject, container: Container) -> None:
    """Admin-only: /ban <telegram_id>"""
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    if not _is_admin(user["telegram_id"]):
        return

    if not command.args:
        await message.reply(t("uz", "usage_ban"))
        return

    try:
        target_id = int(command.args.split()[0])
    except ValueError:
        await message.reply(t("uz", "ban_invalid"))
        return

    await container.users.ban(target_id)
    await message.reply(t("uz", "ban_done", target_id=target_id))
    logger.warning(f"Admin {user['telegram_id']} banned user {target_id}")
