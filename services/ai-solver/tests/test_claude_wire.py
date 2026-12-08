"""Request and response shape of the Claude solver against the SDK call (no HTTP transport).

The anthropic SDK takes only its own httpx2 client for a wire-level mock, and the project
does not add that package, so this test captures the call that the solver makes instead.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_claude_solver_request_and_response_shape():
    response = MagicMock()
    response.content = [MagicMock(text="Yechim: $$x = 5$$")]
    response.usage.input_tokens = 11
    response.usage.output_tokens = 22
    create = AsyncMock(return_value=response)

    from tezmath_ai_solver.modules.solving.infrastructure.claude import MODEL, ClaudeSolver

    solver = ClaudeSolver()
    solver._client = MagicMock()
    solver._client.messages.create = create
    result = await solver.solve("x + 3 = 8", lang="uz")

    kwargs = create.await_args.kwargs
    assert kwargs["model"] == MODEL
    assert kwargs["messages"][0]["role"] == "user"
    assert kwargs["messages"][0]["content"][-1]["type"] == "text"
    assert result.tokens_used == 33
    assert result.latex_source == "x = 5"
