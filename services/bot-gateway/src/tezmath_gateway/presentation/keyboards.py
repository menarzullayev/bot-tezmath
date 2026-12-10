from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tezmath_gateway.presentation.i18n import t, ui_lang


def main_menu_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "kb_solve"), callback_data="menu:solve")],
            [
                InlineKeyboardButton(text=t(lang, "kb_profile"), callback_data="menu:profile"),
                InlineKeyboardButton(text=t(lang, "kb_premium"), callback_data="menu:premium"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "kb_history"), callback_data="menu:history"),
                InlineKeyboardButton(text=t(lang, "kb_settings"), callback_data="menu:settings"),
            ],
        ]
    )


def premium_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "kb_pay_payme"), callback_data="pay:payme:monthly")],
            [InlineKeyboardButton(text=t(lang, "kb_pay_click"), callback_data="pay:click:monthly")],
            [InlineKeyboardButton(text=t(lang, "kb_pay_stars"), callback_data="pay:stars:monthly")],
            [InlineKeyboardButton(text=t(ui_lang(lang), "kb_back"), callback_data="menu:main")],
        ]
    )


def rating_keyboard(solution_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⭐", callback_data=f"rate:{solution_id}:1"),
                InlineKeyboardButton(text="⭐⭐", callback_data=f"rate:{solution_id}:2"),
                InlineKeyboardButton(text="⭐⭐⭐", callback_data=f"rate:{solution_id}:3"),
                InlineKeyboardButton(text="⭐⭐⭐⭐", callback_data=f"rate:{solution_id}:4"),
                InlineKeyboardButton(text="⭐⭐⭐⭐⭐", callback_data=f"rate:{solution_id}:5"),
            ]
        ]
    )


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t("uz", "kb_lang_uz"), callback_data="menu:lang:uz"),
                InlineKeyboardButton(text=t("uz", "kb_lang_ru"), callback_data="menu:lang:ru"),
            ]
        ]
    )
