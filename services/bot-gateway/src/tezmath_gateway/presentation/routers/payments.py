"""Telegram Stars checkout: pre-checkout confirmation and subscription activation."""

from aiogram import F, Router
from aiogram.types import Message, PreCheckoutQuery

from tezmath_gateway.presentation.auth import authorize_user
from tezmath_gateway.presentation.container import Container

router = Router(name="payments")


@router.pre_checkout_query()
async def precheckout_handler(query: PreCheckoutQuery) -> None:
    """Telegram Stars pre-checkout confirmation."""
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, container: Container) -> None:
    """Telegram Stars payment confirmed: activate the subscription."""
    user = await authorize_user(container, message.from_user)
    if user is None:
        return

    payment = message.successful_payment
    if payment is None:
        return
    lang = user.get("language", "uz")

    await container.premium.activate(
        user["id"], months=1, method="stars", amount=payment.total_amount
    )

    msg = (
        "🎉 *Premium faollashtirildi!*\n\n✨ Endi siz cheksiz masala yechishingiz mumkin!"
        if lang == "uz"
        else "🎉 *Premium активирован!*\n\n✨ Теперь вы можете решать неограниченное количество задач!"
    )
    await message.reply(msg, parse_mode="Markdown")
