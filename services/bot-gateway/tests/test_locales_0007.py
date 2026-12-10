"""The locale folders (standard 0007): every key in uz, ru and en; a user whose language is en gets
the text they get today (uz), because SUPPORTED_LANGS stays uz and ru."""

from pathlib import Path

import pytest
from fluent.syntax import FluentParser
from fluent.syntax import ast as fast

from tezmath_gateway.presentation.i18n import SUPPORTED_LANGS, t

LOCALES = Path(__file__).parent.parent / "src" / "tezmath_gateway" / "presentation" / "locales"
ARGS = {
    "limit": "5",
    "remaining": "4",
    "stars": "4",
    "telegram_id": "777001",
    "name": "A*_{<b>&",
    "tier": "Premium ✨",
    "total": "12345",
    "avg": "4.2",
    "joined": "01.02.2026",
    "sub_end": "15.03.2027",
    "price": "12,345",
    "preview": "x*_{<y>}",
    "created": "10.12.2026 14:05",
    "total_users": "12345",
    "premium_users": "999",
    "today_solutions": "42",
    "total_solutions": "12345000",
    "revenue": "12,345,678",
    "new_users": "7",
    "job_id": "job-7",
    "target_id": "777002",
}


def _keys(lang: str) -> set[str]:
    source = (LOCALES / lang / "messages.ftl").read_text(encoding="utf-8")
    body = FluentParser().parse(source).body
    return {entry.id.name for entry in body if isinstance(entry, fast.Message)}


def test_every_locale_folder_has_the_same_keys() -> None:
    uz, ru, en = _keys("uz"), _keys("ru"), _keys("en")
    assert len(uz) >= 47
    assert uz == ru == en, (sorted(uz - ru), sorted(ru - uz), sorted(uz - en), sorted(en - uz))


def test_the_supported_languages_are_unchanged() -> None:
    assert SUPPORTED_LANGS == ("uz", "ru")


def test_admins_see_the_uzbek_admin_text_in_russian_too() -> None:
    assert t("ru", "admin_panel", **ARGS) == t("uz", "admin_panel", **ARGS)


@pytest.mark.parametrize("key", sorted(_keys("uz")))
def test_a_user_whose_language_is_en_gets_the_uz_text(key: str) -> None:
    assert t("en", key, **ARGS) == t("uz", key, **ARGS)
