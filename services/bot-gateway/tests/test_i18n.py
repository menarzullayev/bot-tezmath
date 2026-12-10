"""Bot texts: the Fluent migration keeps every key, language and argument value identical (0007)."""

import json
from pathlib import Path

import pytest

from tezmath_gateway.presentation import i18n
from tezmath_gateway.presentation.i18n import t

GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "i18n_golden.json").read_text("utf-8"))
ISOLATION_MARKS = ("\u2068", "\u2069")


@pytest.mark.parametrize("entry", sorted(GOLDEN))
def test_output_matches_the_pre_migration_text(entry: str) -> None:
    lang, key, arg = entry.split("|")
    if arg == "nokey" or key == "nokey":
        output = t(lang, "no_such_key_xyz")
    elif key == "processing" and lang == "fr":
        output = t(lang, key)
    else:
        output = t(lang, key, limit=int(arg), remaining=int(arg))
    assert output == GOLDEN[entry]


def test_numbers_are_not_grouped_or_wrapped() -> None:
    text = t("uz", "limit_exceeded", limit="1000")
    assert "1000" in text
    assert "1 000" not in text
    assert "1,000" not in text
    rendered = t("uz", "rate_remaining", remaining="5", limit="5")
    assert not any(mark in rendered for mark in ISOLATION_MARKS)


def test_a_6000_character_argument_comes_through_whole() -> None:
    long = "Q" * 6000
    text = t("uz", "rate_remaining", remaining=long, limit="5")
    assert long in text
    assert "{???}" not in text


def test_unknown_language_falls_back_to_uz() -> None:
    assert t("fr", "processing") == t("uz", "processing")


def test_unknown_key_returns_the_key() -> None:
    assert t("uz", "nonexistent_key_xyz") == "nonexistent_key_xyz"


def test_a_format_error_is_logged_with_key_and_language_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # a missing argument is a format error; the text still comes back and the log names key and lang
    with caplog.at_level("WARNING", logger=i18n.logger.name):
        text = t("uz", "limit_exceeded")
    assert text
    records = [r.getMessage() for r in caplog.records if "fluent format error" in r.getMessage()]
    assert records == ["fluent format error key=limit_exceeded lang=uz"]
