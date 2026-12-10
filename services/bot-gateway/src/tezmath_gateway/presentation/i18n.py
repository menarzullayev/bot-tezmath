"""Bot texts in Fluent. One .ftl file per language in `locales/`.

`t(lang, key, **args)`: an unknown language falls back to uz, a key missing in the language falls
back to uz, and an unknown key returns the key itself. Arguments are passed as strings: fluent.runtime
would otherwise format numbers by locale (1000 -> "1 000") and wrap them in isolation marks.
"""

import logging
from functools import cache
from pathlib import Path

from fluent.runtime import FluentBundle, resolver
from fluent.syntax import parse

logger = logging.getLogger(__name__)

# fluent.runtime turns an argument longer than 2500 characters into {???}; a free-text argument
# must come through whole (decision 0007, Fluent checklist).
resolver.MAX_PART_LENGTH = 1_000_000

SUPPORTED_LANGS = ("uz", "ru")
FALLBACK_LANG = "uz"


@cache
def _bundle(lang: str) -> FluentBundle:
    bundle = FluentBundle([lang], use_isolating=False)
    for path in sorted((Path(__file__).parent / "locales" / lang).glob("*.ftl")):
        bundle.add_resource(parse(path.read_text(encoding="utf-8")))
    return bundle


def _format(lang: str, key: str, args: dict[str, str]) -> str | None:
    bundle = _bundle(lang)
    if not bundle.has_message(key):
        return None
    message = bundle.get_message(key)
    if message.value is None:
        return None
    text, errors = bundle.format_pattern(message.value, args)
    if errors:
        # the key and the language only: arguments can hold user text
        logger.warning("fluent format error key=%s lang=%s", key, lang)
    return str(text)


def t(lang: str, key: str, **kwargs: object) -> str:
    lang = lang if lang in SUPPORTED_LANGS else FALLBACK_LANG
    args = {name: str(value) for name, value in kwargs.items()}
    for candidate in (lang, FALLBACK_LANG):
        text = _format(candidate, key, args)
        if text is not None:
            return text
    return key


def ui_lang(lang: str) -> str:
    """For texts that used to have only an `uz` and an `else` (Russian) branch: any language other
    than uz still gets the Russian text, as before (the golden record keeps this; see the PR)."""
    return "uz" if lang == "uz" else "ru"
