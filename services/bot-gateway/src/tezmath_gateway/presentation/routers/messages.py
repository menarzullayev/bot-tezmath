"""Free-text and photo messages: send a solver task, render the answer, keep chat context."""

import io
import logging
from typing import Any

from aiogram import F, Router
from aiogram.types import BufferedInputFile, Message

from tezmath_gateway.modules.solutions.application.solve import publish_solver_task
from tezmath_gateway.modules.solutions.domain.prompts import CONTEXT_WINDOW
from tezmath_gateway.presentation.auth import authorize_user
from tezmath_gateway.presentation.container import Container
from tezmath_gateway.presentation.i18n import t
from tezmath_gateway.presentation.keyboards import premium_keyboard, rating_keyboard
from tezmath_gateway.shared.config import get_settings

logger = logging.getLogger(__name__)

router = Router(name="messages")

MAX_PHOTO_SIZE_MB = 10


async def _download(message: Message, file_id: str) -> bytes:
    bot = message.bot
    if bot is None:
        raise RuntimeError("no bot bound to the message")
    buf = io.BytesIO()
    await bot.download(file_id, destination=buf)
    return buf.getvalue()


async def _send_solution(
    message: Message,
    container: Container,
    result: dict[str, Any],
    lang: str,
    is_premium: bool,
    remaining: int,
) -> None:
    png = container.renderer.to_png(result["solution_text"])
    if png:
        await message.reply_photo(
            BufferedInputFile(png, filename="solution.png"),
            reply_markup=rating_keyboard(result["solution_id"]),
        )
    else:
        await message.reply(
            result["solution_text"],
            reply_markup=rating_keyboard(result["solution_id"]),
        )

    if not is_premium:
        await message.reply(
            t(
                lang,
                "rate_remaining",
                remaining=remaining - 1,
                limit=get_settings().free_daily_limit,
            )
        )


@router.message(F.text & ~F.text.startswith("/"))
async def text_message_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    settings = get_settings()
    lang = user.get("language", "uz")
    is_premium = user.get("is_premium", False)
    allowed_req, remaining = await container.limiter.is_allowed(user["telegram_id"], is_premium)

    if not allowed_req:
        await message.reply(
            t(lang, "limit_exceeded", limit=settings.free_daily_limit),
            reply_markup=premium_keyboard(lang),
        )
        return

    chat_id = message.chat.id
    text = message.text or ""

    await container.chat.save_message(
        chat_id=chat_id,
        user_id=user["telegram_id"],
        username=user.get("username"),
        full_name=user.get("full_name", ""),
        text=text,
        has_image=False,
        image_desc=None,
    )

    chat_history = await container.chat.recent(chat_id, CONTEXT_WINDOW + 1)
    context_history = chat_history[:-1]

    # Re-fetch the most recent image from history so a follow-up like "3" reaches Claude.
    image_data: bytes | None = None
    for msg in reversed(context_history):
        if msg.get("file_id"):
            try:
                image_data = await _download(message, msg["file_id"])
                logger.info("Re-fetched image file_id=%s for context", msg["file_id"])
            except Exception as e:
                logger.warning("Could not re-fetch image: %s", e)
            break

    processing_msg = await message.reply(t(lang, "processing"))

    try:
        result = await publish_solver_task(
            container.solutions,
            container.solver,
            user_id=user["id"],
            telegram_id=user["telegram_id"],
            input_type="text",
            content=text,
            lang=lang,
            image_data=image_data,
            chat_history=context_history,
        )
        await processing_msg.delete()
        await _send_solution(message, container, result, lang, is_premium, remaining)
    except Exception as e:
        logger.error(f"Solver error for user {user['telegram_id']}: {e}")
        await processing_msg.edit_text(t(lang, "error"))


@router.message(F.photo)
@router.message(F.document.mime_type == "application/pdf")  # PDFs also land here (old behaviour)
async def photo_message_handler(message: Message, container: Container) -> None:
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    settings = get_settings()
    lang = user.get("language", "uz")
    is_premium = user.get("is_premium", False)
    allowed_req, remaining = await container.limiter.is_allowed(user["telegram_id"], is_premium)

    if not allowed_req:
        await message.reply(
            t(lang, "limit_exceeded", limit=settings.free_daily_limit),
            reply_markup=premium_keyboard(lang),
        )
        return

    # Legacy: a PDF also reaches here and message.photo is None, so this raises as before.
    if message.photo is None:
        raise RuntimeError("photo handler got a message without photo (legacy PDF route)")
    photo = message.photo[-1]  # highest resolution
    if photo.file_size and photo.file_size > MAX_PHOTO_SIZE_MB * 1024 * 1024:
        await message.reply(t(lang, "photo_too_large"))
        return

    caption = message.caption or ""
    chat_id = message.chat.id
    image_desc = caption or ("matematik masala rasmi" if lang == "uz" else "изображение с задачей")

    await container.chat.save_message(
        chat_id=chat_id,
        user_id=user["telegram_id"],
        username=user.get("username"),
        full_name=user.get("full_name", ""),
        text=caption or None,
        has_image=True,
        image_desc=image_desc,
        file_id=photo.file_id,
    )

    chat_history = await container.chat.recent(chat_id, CONTEXT_WINDOW + 1)
    context_history = chat_history[:-1]  # the current message is the last one

    processing_msg = await message.reply(t(lang, "processing_photo"))

    try:
        result = await publish_solver_task(
            container.solutions,
            container.solver,
            user_id=user["id"],
            telegram_id=user["telegram_id"],
            input_type="photo",
            content=caption,
            image_data=await _download(message, photo.file_id),
            lang=lang,
            chat_history=context_history,
        )
        await processing_msg.delete()
        await _send_solution(message, container, result, lang, is_premium, remaining)
    except Exception as e:
        logger.error(f"Photo solver error for user {user['telegram_id']}: {e}")
        await processing_msg.edit_text(t(lang, "error"))
