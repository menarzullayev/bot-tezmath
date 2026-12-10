# Bot texts, ru. Placeholders are Fluent variables; the code passes them as strings.

welcome = 👋 Добро пожаловать в TezMath!

    📐 Напишите задачу или отправьте фото.
help = 📚 *Помощь*

    ✏️ Напишите задачу — получите решение
    📷 Отправьте фото — задача будет распознана

    {"*"}Команды:*
    /profile — Профиль
    /premium — Подписка
    /history — История
    /settings — Настройки
limit_exceeded = ⚠️ Дневной лимит исчерпан ({ $limit } задач).

    💎 Оформите Premium — без ограничений!
processing = ⏳ Решаю задачу...
error = ❌ Произошла ошибка. Попробуйте ещё раз.
rate_remaining = 📊 Осталось сегодня: { $remaining }/{ $limit }
premium_required = 💎 Эта функция только для Premium пользователей.
banned = 🚫 Аккаунт заблокирован. Обратитесь: @TezMathSupport
choose_language = 🌐 Выберите язык:
settings_saved = ✅ Настройки сохранены.
processing_photo = ⏳ Читаю фото и решаю задачу...
photo_too_large = ❌ Фото слишком большое (max 10MB). Отправьте меньшее.

# Added in the Fluent move of the user texts (0007). Placeholders are Fluent variables.
kb_solve = 📐 Решить задачу
kb_profile = 👤 Профиль
kb_premium = 💎 Premium
kb_history = 📜 История
kb_settings = ⚙️ Настройки
kb_back = 🔙 Назад
kb_pay_payme = 💳 Payme
kb_pay_click = 💳 Click
kb_pay_stars = ⭐ Telegram Stars
kb_lang_uz = 🇺🇿 O'zbek
kb_lang_ru = 🇷🇺 Русский
solve_prompt = ✏️ Напишите задачу или отправьте фото:
settings_prompt = ⚙️ *Настройки*

    Выберите язык:
rating_thanks = ⭐ Спасибо! ({ $stars }/5)
tier_premium = Premium ✨
tier_free = Бесплатный
profile_text = 👤 *Ваш профиль*

    🆔 ID: `{ $telegram_id }`
    👤 Имя: { $name }
    💎 Тип: { $tier }

    📊 *Статистика:*
    ✅ Всего решений: { $total }
    ⭐ Средний рейтинг: { $avg }
    📅 Осталось сегодня: { $remaining }/{ $limit }

    📅 Дата регистрации: { $joined }
premium_active = ✨ Вы уже *Premium* пользователь!

    📅 Истекает: { $sub_end }
premium_offer = 💎 *TezMath Premium*

    ✅ Неограниченное решение задач
    ✅ Быстрый ответ (1 секунда)
    ✅ Отправка фото задач
    ✅ История решений (1 год)
    ✅ Решения с LaTeX рендерингом

    💰 Цена: *{ $price } UZS/мес*

    Выберите способ оплаты:
premium_activated = 🎉 *Premium активирован!*

    ✨ Теперь вы можете решать неограниченное количество задач!
history_empty = 📜 У вас ещё нет решений.
history_header = 📜 *Последние решения:*
history_item = 🔢 `{ $preview }`
    📅 { $created }
invoice_title = TezMath Premium (1 мес)
invoice_description = Безлимитные задачи, быстрые ответы, LaTeX рендеринг
invoice_price_label = Premium
card_button = 💳 Страница оплаты
card_message = 💎 Оформление Premium...

    🔗 Ссылка на оплату готова.
    ⏱ Действует: 15 минут
admin_denied = ⛔ Access denied.
usage_broadcast = Usage: /broadcast <message>
broadcast_queued = ✅ Broadcast queued: job_id={ $job_id }
usage_ban = Usage: /ban <telegram_id>
ban_invalid = ❌ Invalid telegram_id
ban_done = ✅ User { $target_id } banned.

# Admins see this text in Uzbek today, in every language.
admin_panel = 🛠 *Admin Panel*

    👥 Jami foydalanuvchilar: { $total_users }
    💎 Premium: { $premium_users }
    📊 Bugungi yechimlar: { $today_solutions }
    📊 Jami yechimlar: { $total_solutions }
    💰 Oylik daromad: { $revenue } UZS

    📈 Yangi foydalanuvchilar (7 kun): { $new_users }
