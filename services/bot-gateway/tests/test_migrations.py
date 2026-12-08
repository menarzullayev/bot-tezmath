"""Migration adoption: 0001 creates only missing tables and never drops data (0008.45)."""

import os
import sqlite3

from support_db import migrate


def test_adopts_legacy_sqlite_database_without_losing_rows(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(path)
    legacy.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            full_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'uz',
            is_premium INTEGER NOT NULL DEFAULT 0,
            is_banned INTEGER NOT NULL DEFAULT 0,
            subscription_end TEXT,
            referral_code TEXT UNIQUE,
            referred_by INTEGER REFERENCES users(id),
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        INSERT INTO users (telegram_id, full_name, referral_code)
            VALUES (777, 'Legacy User', 'legacy01');
        """
    )
    legacy.commit()
    legacy.close()

    migrate(f"sqlite:///{path}")

    after = sqlite3.connect(path)
    rows = after.execute("SELECT telegram_id, full_name, referral_code FROM users").fetchall()
    tables = {r[0] for r in after.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    after.close()
    assert rows == [(777, "Legacy User", "legacy01")]
    assert {"solutions", "chat_messages", "alembic_version_gateway"} <= tables
    assert "transactions" not in tables  # payment owns it; gateway migrations never create it


def test_downgrade_never_drops_data(tmp_path):
    from alembic import command
    from alembic.config import Config

    from support_db import ROOT

    url = f"sqlite:///{tmp_path / 'down.db'}"
    migrate(url)
    conn = sqlite3.connect(tmp_path / "down.db")
    conn.execute(
        "INSERT INTO users (telegram_id, full_name, language, is_premium, is_banned, "
        "referral_code, created_at, updated_at) VALUES "
        "(1, 'Keep', 'uz', 0, 0, 'keep0001', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
    )
    conn.commit()
    conn.close()

    os.environ["DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.downgrade(cfg, "base")

    conn = sqlite3.connect(tmp_path / "down.db")
    assert conn.execute("SELECT full_name FROM users").fetchall() == [("Keep",)]
    conn.close()
