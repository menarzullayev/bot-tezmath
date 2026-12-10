# bot-gateway

Telegram front door of TezMath: commands, free-text and photo solving through Claude, rating,
premium checkout (Telegram Stars and the payment service), and the admin panel command.

## Layout (L3)

```
src/tezmath_gateway/
  modules/<feature>/domain          ports (Protocols) and pure rules
  modules/<feature>/application     use cases; depend on domain only
  modules/<feature>/infrastructure  SQLAlchemy repositories, Claude, payment HTTP, Redis, LaTeX
  presentation/                     aiogram routers, keyboards, i18n; no infrastructure imports
  runtime/                          wiring (the only place that builds infrastructure), app, main
  shared/                           config, logs, db engine, schema (tables)
```

import-linter (`pyproject.toml`) enforces the direction: domain and application never import
infrastructure, presentation or runtime; presentation never imports infrastructure.

## Database (0008.43, 0008.45)

- `DATABASE_URL` selects PostgreSQL (`postgresql://`), MySQL (`mysql://`) or SQLite. Unset means
  `sqlite:///$SQLITE_PATH` (default `tezmath.db`).
- Tables: `users` (owned by this service; payment and admin-panel read it), `solutions`,
  `chat_messages`. `transactions` is owned by the payment service: this service reads and writes it
  but never creates it.
- Migrations: `alembic upgrade head` (version table `alembic_version_gateway`). Migration 0001 creates
  only missing tables; it never drops data, and downgrade is a no-op.

### Deploy order

1. Run the payment service migration (creates `transactions`).
2. Run this service's migration (`alembic upgrade head`) and start the bot.

The gateway's own migration does not create `transactions`, so step 1 must come first, or the
premium and transaction writes fail until it runs.

## Tests

```powershell
cd services/bot-gateway
uv sync --frozen --all-groups
$env:BOT_TOKEN = "123456:TEST"; $env:ANTHROPIC_API_KEY = "test-key"
uv run pytest -q
```

`DATABASE_URL` unset uses a SQLite temp file. Set it to run the same suite on PostgreSQL or MySQL
(each service uses its own database, for example `ci_tezmath_gateway`).

## Known behaviour, owner decisions pending

- Admin `/broadcast` and `/ban` handlers exist but are **not registered** (registered emas, qaror kerak).
- Production webhook mode: aiogram's aiohttp receiver on `WEBHOOK_PORT` (default 8080) serves only `/webhook`, checking the `X-Telegram-Bot-Api-Secret-Token` header; `/health` is on `127.0.0.1:PROBE_PORT` (default 9120). A placeholder `WEBHOOK_SECRET` (unset or `dev_secret`) refuses to start.
- Photo messages and PDF documents share one handler; a PDF raises (legacy route).
- `get_or_create_user` returns the row from before its update (pinned by tests).

## Texts

- User texts live in `src/tezmath_gateway/presentation/locales/uz.ftl` and `ru.ftl` (Fluent). Numbers are passed as strings and formatted where they were before.
- AI prompts (`src/tezmath_gateway/modules/solutions/domain/prompts.py`) are not user texts and stay in code.
- Texts that used to have only an uz and an `else` (Russian) branch still give Russian for any language other than uz (`ui_lang` in `presentation/i18n.py`); the golden record keeps this behaviour.
- `docs/0007/user-texts-before.tsv` and `user-texts-after.tsv` are the output of `docs/0007/list_user_texts.py` before and after the move.
