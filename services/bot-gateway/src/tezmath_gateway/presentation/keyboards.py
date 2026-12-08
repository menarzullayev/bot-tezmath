from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    buttons = {
        "uz": [
            [InlineKeyboardButton(text="📐 Masala yechish", callback_data="menu:solve")],
            [
                InlineKeyboardButton(text="👤 Profil", callback_data="menu:profile"),
                InlineKeyboardButton(text="💎 Premium", callback_data="menu:premium"),
            ],
            [
                InlineKeyboardButton(text="📜 Tarix", callback_data="menu:history"),
                InlineKeyboardButton(text="⚙️ Sozlamalar", callback_data="menu:settings"),
            ],
        ],
        "ru": [
            [InlineKeyboardButton(text="📐 Решить задачу", callback_data="menu:solve")],
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile"),
                InlineKeyboardButton(text="💎 Premium", callback_data="menu:premium"),
            ],
            [
                InlineKeyboardButton(text="📜 История", callback_data="menu:history"),
                InlineKeyboardButton(text="⚙️ Настройки", callback_data="menu:settings"),
            ],
        ],
    }
    return InlineKeyboardMarkup(inline_keyboard=buttons.get(lang, buttons["uz"]))


def premium_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Payme", callback_data="pay:payme:monthly")],
            [InlineKeyboardButton(text="💳 Click", callback_data="pay:click:monthly")],
            [InlineKeyboardButton(text="⭐ Telegram Stars", callback_data="pay:stars:monthly")],
            [
                InlineKeyboardButton(
                    text="🔙 Orqaga" if lang == "uz" else "🔙 Назад", callback_data="menu:main"
                )
            ],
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
                InlineKeyboardButton(text="🇺🇿 O'zbek", callback_data="menu:lang:uz"),
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="menu:lang:ru"),
            ]
        ]
    )
