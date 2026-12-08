"""Characterization of the Claude request builder (services/queue_producer._build_messages)."""

import base64

from tezmath_gateway.modules.solutions.domain import prompts as queue_producer


def test_build_messages_without_history_sends_only_current_text():
    msgs = queue_producer._build_messages(
        history=[], current_text="x+3=8", current_image=None, lang="uz"
    )
    assert msgs == [{"role": "user", "content": [{"type": "text", "text": "x+3=8"}]}]


def test_build_messages_empty_text_uses_localised_fallback():
    uz = queue_producer._build_messages(history=[], current_text="", current_image=None, lang="uz")
    ru = queue_producer._build_messages(history=[], current_text="", current_image=None, lang="ru")
    assert uz[0]["content"][0]["text"] == "Rasmda ko'rsatilgan masalani yeching."
    assert ru[0]["content"][0]["text"] == "Решите задачу на изображении."


def test_build_messages_history_block_and_ack_uz():
    history = [
        {
            "full_name": "Ali",
            "username": "ali",
            "text": "salom",
            "has_image": 0,
            "image_desc": None,
        },
        {
            "full_name": "",
            "username": "bob",
            "text": None,
            "has_image": 1,
            "image_desc": "uchburchak",
        },
    ]
    msgs = queue_producer._build_messages(
        history=history, current_text="3", current_image=None, lang="uz"
    )

    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == (
        "--- Guruh suhbati konteksti (oxirgi xabarlar) ---\n"
        "[Ali]: salom\n"
        "[bob]: 📷 uchburchak\n"
        "--- Kontekst tugadi ---\n\n"
        "Yuqoridagi kontekstga asoslanib so'rovga javob bering."
    )
    assert msgs[1] == {
        "role": "assistant",
        "content": "Tushundim, guruh suhbati kontekstini ko'rib chiqdim.",
    }
    assert msgs[2] == {"role": "user", "content": [{"type": "text", "text": "3"}]}


def test_build_messages_image_is_base64_jpeg_before_text():
    raw = b"\xff\xd8fakejpeg"
    msgs = queue_producer._build_messages(
        history=[], current_text="bu rasm", current_image=raw, lang="ru"
    )
    image_block, text_block = msgs[0]["content"]
    assert image_block["type"] == "image"
    assert image_block["source"] == {
        "type": "base64",
        "media_type": "image/jpeg",
        "data": base64.b64encode(raw).decode(),
    }
    assert text_block == {"type": "text", "text": "bu rasm"}


def test_context_window_constant_and_prompts_are_language_specific():
    assert queue_producer.CONTEXT_WINDOW == 10
    assert "TezMath" in queue_producer.SYSTEM_PROMPT_UZ
    assert "TezMath" in queue_producer.SYSTEM_PROMPT_RU
    assert queue_producer.SYSTEM_PROMPT_UZ != queue_producer.SYSTEM_PROMPT_RU
