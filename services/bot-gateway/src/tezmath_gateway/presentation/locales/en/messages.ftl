# Draft, not offered to users, needs the owner's review.
# Texts for the en locale; a user whose language is en gets uz (SUPPORTED_LANGS).

welcome = 👋 Hello! Welcome to the TezMath bot!

    📐 Write your math problem or send a photo.
help = 📚 *Help*

    ✏️ Send text — the problem is solved
    📷 Send a photo — the problem is read and solved

    {"*"}Commands:*
    /profile — Your profile
    /premium — Premium subscription
    /history — Recent solutions
    /settings — Settings
limit_exceeded = ⚠️ Your free daily limit is used up ({ $limit } times).

    💎 Get Premium for unlimited use!
processing = ⏳ Solving the problem...
error = ❌ An error occurred. Please try again.
rate_remaining = 📊 Left today: { $remaining }/{ $limit }
premium_required = 💎 This feature is for Premium users only.
banned = 🚫 Your account is blocked. Contact: @TezMathSupport
choose_language = 🌐 Choose a language:
settings_saved = ✅ Settings saved.
processing_photo = ⏳ Reading the photo and solving the problem...
photo_too_large = ❌ The photo is too large (max 10MB). Send a smaller one.
kb_solve = 📐 Solve a problem
kb_profile = 👤 Profile
kb_premium = 💎 Premium
kb_history = 📜 History
kb_settings = ⚙️ Settings
kb_back = 🔙 Back
kb_pay_payme = 💳 Payme
kb_pay_click = 💳 Click
kb_pay_stars = ⭐ Telegram Stars
kb_lang_uz = 🇺🇿 O'zbek
kb_lang_ru = 🇷🇺 Русский
solve_prompt = ✏️ Write your problem or send a photo:
settings_prompt = ⚙️ *Settings*

    Choose a language:
rating_thanks = ⭐ Thank you! ({ $stars }/5)
tier_premium = Premium ✨
tier_free = Free
profile_text = 👤 *Your profile*

    🆔 ID: `{ $telegram_id }`
    👤 Name: { $name }
    💎 Plan: { $tier }

    📊 *Statistics:*
    ✅ Total solutions: { $total }
    ⭐ Average rating: { $avg }
    📅 Left today: { $remaining }/{ $limit }

    📅 Registered: { $joined }
premium_active = ✨ You are already a *Premium* user!

    📅 Valid until: { $sub_end }
premium_offer = 💎 *TezMath Premium*

    ✅ Unlimited problem solving
    ✅ Fast answers (1 second)
    ✅ Send problems as photos
    ✅ Solution history (1 year)
    ✅ Solutions rendered in LaTeX

    💰 Price: *{ $price } UZS/month*

    Choose a payment method:
premium_activated = 🎉 *Premium activated!*

    ✨ Now you can solve unlimited problems!
history_empty = 📜 You have no solutions yet.
history_header = 📜 *Recent solutions:*
history_item = 🔢 `{ $preview }`
    📅 { $created }
invoice_title = TezMath Premium (1 month)
invoice_description = Unlimited problem solving, fast answers, LaTeX rendering
invoice_price_label = Premium
card_button = 💳 Payment page
card_message = 💎 Premium is being activated...

    🔗 The payment link is ready.
    ⏱ Valid for: 15 minutes
admin_denied = ⛔ Access denied.
admin_panel = 🛠 *Admin Panel*

    👥 Total users: { $total_users }
    💎 Premium: { $premium_users }
    📊 Solutions today: { $today_solutions }
    📊 Total solutions: { $total_solutions }
    💰 Monthly revenue: { $revenue } UZS

    📈 New users (7 days): { $new_users }
usage_broadcast = Usage: /broadcast <message>
broadcast_queued = ✅ Broadcast queued: job_id={ $job_id }
usage_ban = Usage: /ban <telegram_id>
ban_invalid = ❌ Invalid telegram_id
ban_done = ✅ User { $target_id } banned.
