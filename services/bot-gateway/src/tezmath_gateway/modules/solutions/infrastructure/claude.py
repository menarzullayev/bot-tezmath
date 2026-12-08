from collections.abc import Iterable
from typing import Any, cast

import anthropic
from anthropic.types import MessageParam, TextBlock

from tezmath_gateway.modules.solutions.domain.ports import SOLVER_MAX_TOKENS, SOLVER_MODEL
from tezmath_gateway.shared.config import get_settings


class AnthropicSolver:
    """Claude Messages API adapter (dev mode, direct call instead of RabbitMQ)."""

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        self._client = client

    def _get_client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(api_key=get_settings().anthropic_api_key)
        return self._client

    async def complete(self, *, system: str, messages: list[dict[str, Any]]) -> tuple[str, int]:
        response = await self._get_client().messages.create(
            model=SOLVER_MODEL,
            max_tokens=SOLVER_MAX_TOKENS,
            system=system,
            messages=cast(Iterable[MessageParam], messages),
        )
        block = response.content[0]
        if not isinstance(block, TextBlock):
            raise RuntimeError(f"unexpected Claude content block: {block.type}")
        text = block.text
        tokens = response.usage.input_tokens + response.usage.output_tokens
        return text, tokens
