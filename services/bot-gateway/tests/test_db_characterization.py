"""Characterization of the bot-gateway SQLite data layer (database/queries.py) as it behaves today.

Pins the observable behaviour (return shapes, defaults, ownership checks, idempotent updates)
so the SQLAlchemy move (0008.45) can be proven behaviour-equivalent. Runs on a temp SQLite file.
"""

import re
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio

import legacy_api as queries
from tezmath_gateway.shared import db as connection


@pytest_asyncio.fixture
async def db(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "DB_PATH", str(tmp_path / "gateway.db"))
    monkeypatch.setattr(connection, "_db", None)
    yield
    await connection.close_db()


@pytest.mark.asyncio
async def test_get_or_create_user_creates_row_with_defaults(db):
    user = await queries.get_or_create_user(telegram_id=1001, username="ali", full_name="Ali A")

    assert user["telegram_id"] == 1001
    assert user["username"] == "ali"
    assert user["full_name"] == "Ali A"
    assert user["language"] == "uz"
    assert user["is_premium"] == 0
    assert user["is_banned"] == 0
    assert user["subscription_end"] is None
    assert user["referred_by"] is None
    assert re.fullmatch(r"[a-z0-9]{8}", user["referral_code"])
    assert isinstance(user["id"], int)


@pytest.mark.asyncio
async def test_get_or_create_user_existing_keeps_id_and_updates_names(db):
    first = await queries.get_or_create_user(telegram_id=1002, username="old", full_name="Old")
    second = await queries.get_or_create_user(telegram_id=1002, username="new", full_name="New")

    assert second["id"] == first["id"]
    # quirk pinned: the returned dict is the row read BEFORE the UPDATE, so it is stale
    assert second["username"] == "old"
    assert second["full_name"] == "Old"
    assert second["referral_code"] == first["referral_code"]

    # ...but the UPDATE was persisted; the next call sees the new values
    third = await queries.get_or_create_user(telegram_id=1002, username="x", full_name="Y")
    assert third["username"] == "new"
    assert third["full_name"] == "New"


@pytest.mark.asyncio
async def test_get_or_create_user_allows_null_username(db):
    user = await queries.get_or_create_user(telegram_id=1003, username=None, full_name="No Name")
    assert user["username"] is None


@pytest.mark.asyncio
async def test_ban_and_is_banned(db):
    assert await queries.is_user_banned(4242) is False  # unknown user is not banned
    await queries.get_or_create_user(telegram_id=4242, username=None, full_name="X")
    assert await queries.is_user_banned(4242) is False

    await queries.ban_user(4242)

    assert await queries.is_user_banned(4242) is True
    banned = await queries.get_or_create_user(telegram_id=4242, username=None, full_name="X")
    assert banned["is_banned"] == 1


@pytest.mark.asyncio
async def test_get_user_stats_unknown_user_defaults(db):
    stats = await queries.get_user_stats(999_999)
    assert stats == {"total_solutions": 0, "avg_rating": 0.0, "joined_at": "—"}


@pytest.mark.asyncio
async def test_get_user_stats_counts_and_averages_ratings(db):
    user = await queries.get_or_create_user(telegram_id=2001, username=None, full_name="S")
    s1 = await queries.save_solution(
        user_id=user["id"],
        input_type="text",
        input_text="x+1=2",
        solution_text="x=1",
        model_used="m",
        tokens_used=10,
    )
    await queries.save_solution(
        user_id=user["id"],
        input_type="text",
        input_text="x+2=2",
        solution_text="x=0",
        model_used="m",
        tokens_used=10,
    )
    await queries.save_solution_rating(s1, user["id"], 5)

    stats = await queries.get_user_stats(user["id"])

    assert stats["total_solutions"] == 2
    # NULL ratings are ignored by AVG: only the 5 counts
    assert stats["avg_rating"] == 5.0
    assert stats["joined_at"] == str(user["created_at"])[:10]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", stats["joined_at"])


@pytest.mark.asyncio
async def test_get_user_stats_rounds_average_to_one_decimal(db):
    user = await queries.get_or_create_user(telegram_id=2002, username=None, full_name="R")
    ids = []
    for _ in range(3):
        ids.append(
            await queries.save_solution(
                user_id=user["id"],
                input_type="text",
                input_text="q",
                solution_text="a",
                model_used="m",
                tokens_used=1,
            )
        )
    for sid, stars in zip(ids, (4, 4, 5), strict=True):
        await queries.save_solution_rating(sid, user["id"], stars)

    stats = await queries.get_user_stats(user["id"])
    assert stats["avg_rating"] == 4.3  # 13/3 = 4.333 rounded to one decimal


@pytest.mark.asyncio
async def test_save_solution_rating_only_for_owner(db):
    owner = await queries.get_or_create_user(telegram_id=3001, username=None, full_name="O")
    other = await queries.get_or_create_user(telegram_id=3002, username=None, full_name="P")
    sid = await queries.save_solution(
        user_id=owner["id"],
        input_type="text",
        input_text="q",
        solution_text="a",
        model_used="m",
        tokens_used=1,
    )

    await queries.save_solution_rating(sid, other["id"], 1)  # not the owner: no-op
    assert (await queries.get_user_stats(owner["id"]))["avg_rating"] == 0.0

    await queries.save_solution_rating(sid, owner["id"], 3)
    assert (await queries.get_user_stats(owner["id"]))["avg_rating"] == 3.0


@pytest.mark.asyncio
async def test_save_solution_returns_increasing_ids(db):
    user = await queries.get_or_create_user(telegram_id=3100, username=None, full_name="I")
    kwargs = {
        "user_id": user["id"],
        "input_type": "photo",
        "input_text": "",
        "solution_text": "s",
        "model_used": "claude",
        "tokens_used": 3,
    }
    first = await queries.save_solution(**kwargs)
    second = await queries.save_solution(**kwargs)
    assert second > first


@pytest.mark.asyncio
async def test_get_solution_history_newest_first_with_limit_and_parsed_dates(db):
    user = await queries.get_or_create_user(telegram_id=4001, username=None, full_name="H")
    ids = []
    for i in range(7):
        ids.append(
            await queries.save_solution(
                user_id=user["id"],
                input_type="text",
                input_text=f"task {i}",
                solution_text="s",
                model_used="m",
                tokens_used=1,
            )
        )
    # Make created_at strictly ordered so the ORDER BY is deterministic
    base = datetime.fromisoformat("2026-01-01 10:00:00")
    db_conn = await connection.get_db()
    for i, sid in enumerate(ids):
        await db_conn.execute(
            "UPDATE solutions SET created_at=? WHERE id=?",
            ((base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"), sid),
        )
    await db_conn.commit()

    history = await queries.get_solution_history(user["id"], limit=5)

    assert [h["input_text"] for h in history] == [f"task {i}" for i in (6, 5, 4, 3, 2)]
    assert all(isinstance(h["created_at"], datetime) for h in history)
    assert history[0]["created_at"] == base + timedelta(minutes=6)
    assert set(history[0]) == {"id", "input_text", "created_at"}


@pytest.mark.asyncio
async def test_get_solution_history_empty_for_unknown_user(db):
    assert await queries.get_solution_history(123_456) == []


@pytest.mark.asyncio
async def test_update_user_language(db):
    user = await queries.get_or_create_user(telegram_id=5001, username=None, full_name="L")
    await queries.update_user_language(user["id"], "ru")

    db_conn = await connection.get_db()
    cursor = await db_conn.execute("SELECT language FROM users WHERE id=?", (user["id"],))
    row = await cursor.fetchone()
    assert row["language"] == "ru"


@pytest.mark.asyncio
async def test_apply_referral_sets_referrer_once_and_rejects_self(db):
    referrer = await queries.get_or_create_user(telegram_id=6001, username=None, full_name="R")
    newcomer = await queries.get_or_create_user(telegram_id=6002, username=None, full_name="N")
    other = await queries.get_or_create_user(telegram_id=6003, username=None, full_name="O")

    db_conn = await connection.get_db()

    async def referred_by(uid):
        cursor = await db_conn.execute("SELECT referred_by FROM users WHERE id=?", (uid,))
        return (await cursor.fetchone())["referred_by"]

    await queries.apply_referral(newcomer["id"], referrer["referral_code"])
    assert await referred_by(newcomer["id"]) == referrer["id"]

    # second referral does not overwrite (referred_by IS NULL guard)
    await queries.apply_referral(newcomer["id"], other["referral_code"])
    assert await referred_by(newcomer["id"]) == referrer["id"]

    # self-referral is ignored
    await queries.apply_referral(referrer["id"], referrer["referral_code"])
    assert await referred_by(referrer["id"]) is None

    # unknown code is ignored
    await queries.apply_referral(other["id"], "nosuchcd")
    assert await referred_by(other["id"]) is None


@pytest.mark.asyncio
async def test_activate_premium_sets_flags_and_records_completed_transaction(db):
    user = await queries.get_or_create_user(telegram_id=7001, username=None, full_name="P")
    await queries.activate_premium(user["id"], months=1, method="stars", amount=150)

    db_conn = await connection.get_db()
    cursor = await db_conn.execute(
        "SELECT is_premium, subscription_end FROM users WHERE id=?", (user["id"],)
    )
    row = await cursor.fetchone()
    assert row["is_premium"] == 1
    end = datetime.fromisoformat(row["subscription_end"])
    delta = end - datetime.now(UTC).replace(tzinfo=None)
    assert timedelta(days=27) < delta < timedelta(days=32)

    cursor = await db_conn.execute(
        "SELECT user_id, amount, method, status, period FROM transactions WHERE user_id=?",
        (user["id"],),
    )
    tx = await cursor.fetchall()
    assert len(tx) == 1
    assert (tx[0]["amount"], tx[0]["method"], tx[0]["status"], tx[0]["period"]) == (
        150,
        "stars",
        "completed",
        "monthly",
    )


@pytest.mark.asyncio
async def test_save_chat_message_and_recent_order_and_limit(db):
    for i in range(4):
        await queries.save_chat_message(
            chat_id=-100,
            user_id=1,
            username="u",
            full_name="U",
            text=f"m{i}",
            has_image=False,
            image_desc=None,
        )
    await queries.save_chat_message(
        chat_id=-100,
        user_id=2,
        username=None,
        full_name="Photo",
        text=None,
        has_image=True,
        image_desc="a triangle",
        file_id="FILE1",
    )
    await queries.save_chat_message(
        chat_id=-200,
        user_id=3,
        username=None,
        full_name="Other chat",
        text="elsewhere",
        has_image=False,
        image_desc=None,
    )

    # Make created_at strictly ordered (same-second inserts would tie)
    db_conn = await connection.get_db()
    cursor = await db_conn.execute("SELECT id FROM chat_messages WHERE chat_id=-100 ORDER BY id")
    ids = [r["id"] for r in await cursor.fetchall()]
    base = datetime.fromisoformat("2026-01-01 09:00:00")
    for i, mid in enumerate(ids):
        await db_conn.execute(
            "UPDATE chat_messages SET created_at=? WHERE id=?",
            ((base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"), mid),
        )
    await db_conn.commit()

    recent = await queries.get_recent_chat_messages(-100, limit=3)

    # last 3 by created_at, returned oldest-first; other chat excluded
    assert [m["text"] for m in recent] == ["m2", "m3", None]
    assert recent[-1]["has_image"] == 1
    assert recent[-1]["image_desc"] == "a triangle"
    assert recent[-1]["file_id"] == "FILE1"
    assert set(recent[0]) == {"full_name", "username", "text", "has_image", "image_desc", "file_id"}


@pytest.mark.asyncio
async def test_get_admin_stats_empty_database_is_all_zero(db):
    stats = await queries.get_admin_stats()
    assert stats == {
        "total_users": 0,
        "premium_users": 0,
        "new_users_7d": 0,
        "total_solutions": 0,
        "today_solutions": 0,
        "monthly_revenue": 0,
    }


@pytest.mark.asyncio
async def test_get_admin_stats_counts_users_solutions_and_revenue(db):
    u1 = await queries.get_or_create_user(telegram_id=8001, username=None, full_name="A")
    await queries.get_or_create_user(telegram_id=8002, username=None, full_name="B")
    await queries.activate_premium(u1["id"], months=1, method="click", amount=30_000)
    await queries.save_solution(
        user_id=u1["id"],
        input_type="text",
        input_text="q",
        solution_text="s",
        model_used="m",
        tokens_used=1,
    )

    stats = await queries.get_admin_stats()

    assert stats["total_users"] == 2
    assert stats["premium_users"] == 1
    assert stats["new_users_7d"] == 2
    assert stats["total_solutions"] == 1
    assert stats["today_solutions"] == 1
    assert stats["monthly_revenue"] == 30_000


@pytest.mark.asyncio
async def test_schema_creation_is_idempotent_and_keeps_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "DB_PATH", str(tmp_path / "again.db"))
    monkeypatch.setattr(connection, "_db", None)
    await queries.get_or_create_user(telegram_id=9001, username=None, full_name="K")
    await connection.close_db()

    # reopen the same file: _init_schema runs again and must not drop data
    user = await queries.get_or_create_user(telegram_id=9001, username=None, full_name="K")
    await connection.close_db()
    assert user["telegram_id"] == 9001
