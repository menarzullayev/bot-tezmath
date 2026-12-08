# AGENTS.md

Guidance for coding agents working in this repository.

## Layout

Each service under `services/` is its own uv project with its own `uv.lock`. Services follow the L3 layout:
`src/<pkg>/modules/<feature>/{domain,application,infrastructure}/`, thin `presentation/`, `runtime/` (app assembly, entry point) and `shared/` (config, db, observability).
`[tool.importlinter]` contracts forbid `domain` and `application` from importing outer layers; CI enforces them.

## Commands (run inside a service directory)

```bash
uv sync --frozen --all-groups
uv run ruff format --check . && uv run ruff check .
uv run mypy          # strict, python 3.14
uv run pytest -q
uv build
```

## Rules

- Never commit secrets, `.env` files or tokens. Use `.env.example` for placeholders.
- Typing: no `ignore_missing_imports` globally; per-package overrides only, with a reason comment.
- Probes (`/ready`, `/metrics`) bind to `127.0.0.1` only. The public API serves `/health` only.
- Dependency versions follow `docs/standards/python-dependencies.md` in the central repository.
- Do not merge pull requests; the repository owner merges after CI is green.
