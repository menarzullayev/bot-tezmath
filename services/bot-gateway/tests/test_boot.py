"""Boot checks for bot-gateway: JSON logging, handler registration, Claude call wire format."""

import json
import logging
import os

os.environ.setdefault("BOT_TOKEN", "123456:ABCDEF-fake-token-for-tests")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")

import anthropic
import httpx2
import pytest

from tezmath_gateway.modules.solutions.application.solve import publish_solver_task
from tezmath_gateway.modules.solutions.infrastructure.claude import AnthropicSolver
from tezmath_gateway.runtime.app import build_dispatcher
from tezmath_gateway.shared.logging_setup import configure_logging


def test_setup_logging_emits_json(capsys):
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        configure_logging("INFO")
        logging.getLogger("tezmath.test").info("hello json")
        out = capsys.readouterr().out.strip().splitlines()[-1]
        record = json.loads(out)
        assert record["message"] == "hello json"
        assert record["levelname"] == "INFO"
        assert record["name"] == "tezmath.test"
    finally:
        for h in list(root.handlers):
            if h not in before:
                root.removeHandler(h)


def test_build_dispatcher_registers_all_handlers():
    from aiogram import Bot

    from tezmath_gateway.runtime.wiring import build_container

    dp = build_dispatcher(build_container(Bot(token="123456:TEST")))
    routers = dp.sub_routers
    registered = sum(
        len(r.message.handlers)
        + len(r.callback_query.handlers)
        + len(r.pre_checkout_query.handlers)
        for r in routers
    )
    assert registered >= 12
    # 9 commands (incl. admin /broadcast, /ban), text, photo, pdf, payment,
    # 3 callbacks, pre-checkout
    assert registered == 17


class _Store:
    def __init__(self) -> None:
        self.saved: dict[str, object] = {}

    async def save(self, **kwargs: object) -> int:
        self.saved.update(kwargs)
        return 99


@pytest.mark.asyncio
async def test_publish_solver_task_wire_format_against_real_sdk_client():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-4-6",
                "content": [{"type": "text", "text": "Javob: 5"}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 7, "output_tokens": 9},
            },
        )

    client = anthropic.AsyncAnthropic(
        api_key="test-key", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    )
    store = _Store()

    result = await publish_solver_task(
        store,
        AnthropicSolver(client=client),
        user_id=1,
        telegram_id=2,
        input_type="text",
        content="x+3=8",
        lang="uz",
    )

    assert seen["path"] == "/v1/messages"
    assert seen["body"]["max_tokens"] == 8192
    assert result["solution_id"] == 99
    assert result["solution_text"] == "Javob: 5"
    assert store.saved["tokens_used"] == 16
