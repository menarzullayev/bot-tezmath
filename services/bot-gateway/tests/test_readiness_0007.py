"""Readiness for the heartbeat and /ready: getMe every minute and the live database check."""

from typing import cast

import pytest
from aiogram import Bot

from tezmath_gateway.runtime.readiness import pulse_and_check
from tezmath_gateway.shared import db, observability


class _Bot:
    def __init__(self, fail: bool) -> None:
        self.fail = fail
        self.calls = 0
        self.timeouts: list[object] = []

    async def get_me(self, request_timeout: object = None) -> None:
        self.calls += 1
        self.timeouts.append(request_timeout)
        if self.fail:
            raise ConnectionError("telegram unreachable")


def _as_bot(fake: _Bot) -> Bot:
    return cast(Bot, fake)


@pytest.fixture
def db_up(monkeypatch: pytest.MonkeyPatch) -> None:
    async def live() -> bool:
        observability.mark_db_ok()
        return True

    monkeypatch.setattr(db, "check_live", live)


async def test_ready_when_getme_and_database_both_pass(db_up: None) -> None:
    bot = _Bot(fail=False)
    assert await pulse_and_check(_as_bot(bot)) is True
    assert bot.calls == 1
    assert observability.is_ready()


async def test_a_failed_getme_is_not_ready_and_the_database_is_still_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checked: list[int] = []

    async def live() -> bool:
        checked.append(1)
        observability.mark_db_ok()
        return True

    monkeypatch.setattr(db, "check_live", live)
    monkeypatch.setattr(observability, "_telegram_ok_at", None)  # no good call recently
    assert await pulse_and_check(_Bot(fail=True)) is False
    assert checked == [1]


async def test_a_down_database_is_not_ready_even_when_telegram_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def down() -> bool:
        observability.mark_db_down()
        return False

    monkeypatch.setattr(db, "check_live", down)
    assert await pulse_and_check(_Bot(fail=False)) is False
    assert not observability.is_ready()


async def test_getme_has_its_own_short_timeout(db_up: None) -> None:
    bot = _Bot(fail=False)
    await pulse_and_check(_as_bot(bot))
    assert bot.timeouts == [10]
