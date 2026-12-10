# Bot texts, uz. Placeholders are Fluent variables; the code passes them as strings.

welcome = 👋 Assalomu alaykum! TezMath botiga xush kelibsiz!

    📐 Matematika masalangizni yozing yoki rasm yuboring.
help = 📚 *Yordam*

    ✏️ Matn yuboring — masala yechilib beriladi
    📷 Rasm yuboring — masala o'qilib yechilib beriladi

    {"*"}Buyruqlar:*
    /profile — Profilingiz
    /premium — Premium obuna
    /history — So'nggi yechimlar
    /settings — Sozlamalar
limit_exceeded = ⚠️ Bugunlik bepul limitingiz tugadi ({ $limit } ta).

    💎 Premium obuna oling — cheksiz foydalaning!
processing = ⏳ Masala yechilmoqda...
error = ❌ Xatolik yuz berdi. Qayta urinib ko'ring.
rate_remaining = 📊 Bugun qolgan: { $remaining }/{ $limit }
premium_required = 💎 Bu funksiya faqat Premium foydalanuvchilar uchun.
banned = 🚫 Hisobingiz bloklangan. Murojaat: @TezMathSupport
choose_language = 🌐 Tilni tanlang:
settings_saved = ✅ Sozlamalar saqlandi.
processing_photo = ⏳ Rasm o'qilmoqda va masala yechilmoqda...
photo_too_large = ❌ Rasm juda katta (max 10MB). Kichikroq rasm yuboring.

# Added in the Fluent move of the user texts (0007). Placeholders are Fluent variables.
kb_solve = 📐 Masala yechish
kb_profile = 👤 Profil
kb_premium = 💎 Premium
kb_history = 📜 Tarix
kb_settings = ⚙️ Sozlamalar
kb_back = 🔙 Orqaga
kb_pay_payme = 💳 Payme
kb_pay_click = 💳 Click
kb_pay_stars = ⭐ Telegram Stars
kb_lang_uz = 🇺🇿 O'zbek
kb_lang_ru = 🇷🇺 Русский
solve_prompt = ✏️ Masalangizni yozing yoki rasm yuboring:
settings_prompt = ⚙️ *Sozlamalar*

    Tilni tanlang:
rating_thanks = ⭐ Rahmat! ({ $stars }/5)
tier_premium = Premium ✨
tier_free = Bepul
profile_text = 👤 *Profilingiz*

    🆔 ID: `{ $telegram_id }`
    👤 Ism: { $name }
    💎 Tur: { $tier }

    📊 *Statistika:*
    ✅ Jami yechimlar: { $total }
    ⭐ O'rtacha reyting: { $avg }
    📅 Bugun qolgan: { $remaining }/{ $limit }

    📅 Ro'yxatdan o'tgan: { $joined }
premium_active = ✨ Siz allaqachon *Premium* foydalanuvchisiz!

    📅 Muddati: { $sub_end }
premium_offer = 💎 *TezMath Premium*

    ✅ Cheksiz masalalar yechish
    ✅ Tezkor javob (1 soniya)
    ✅ Rasm orqali masala yuborish
    ✅ Yechim tarixi (1 yillik)
    ✅ LaTeX render qilingan yechimlar

    💰 Narx: *{ $price } UZS/oy*

    To'lov usulini tanlang:
premium_activated = 🎉 *Premium faollashtirildi!*

    ✨ Endi siz cheksiz masala yechishingiz mumkin!
history_empty = 📜 Sizda hali yechimlar yo'q.
history_header = 📜 *So'nggi yechimlar:*
history_item = 🔢 `{ $preview }`
    📅 { $created }
invoice_title = TezMath Premium (1 oy)
invoice_description = Cheksiz masala yechish, tez javob, LaTeX render
invoice_price_label = Premium
card_button = 💳 To'lov sahifasi
card_message = 💎 Premium olinmoqda...

    🔗 To'lov havolasi tayyor.
    ⏱ Muddat: 15 daqiqa
admin_denied = ⛔ Access denied.
admin_panel = 🛠 *Admin Panel*

    👥 Jami foydalanuvchilar: { $total_users }
    💎 Premium: { $premium_users }
    📊 Bugungi yechimlar: { $today_solutions }
    📊 Jami yechimlar: { $total_solutions }
    💰 Oylik daromad: { $revenue } UZS

    📈 Yangi foydalanuvchilar (7 kun): { $new_users }
usage_broadcast = Usage: /broadcast <message>
broadcast_queued = ✅ Broadcast queued: job_id={ $job_id }
usage_ban = Usage: /ban <telegram_id>
ban_invalid = ❌ Invalid telegram_id
ban_done = ✅ User { $target_id } banned.
