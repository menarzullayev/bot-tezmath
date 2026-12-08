"""Characterization tests for the AI solver worker and solver chain.

Covers the task handler (success, no-render, image, error reply, swallowed publish failure),
the fallback order, the $$...$$ extraction and the solutions insert.
Only the import lines change in the L3 move.
"""

import base64
import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

import pytest

from tezmath_ai_solver.modules.solving.application.fallback import FallbackSolver
from tezmath_ai_solver.modules.solving.domain.result import SolverResult
from tezmath_ai_solver.modules.solving.infrastructure.claude import ClaudeSolver
from tezmath_ai_solver.runtime import worker


class _Ctx:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *exc: object) -> bool:
        return False


class FakeMessage:
    def __init__(self, payload: dict, publish: AsyncMock | None = None) -> None:
        self.body = json.dumps(payload).encode()
        self.correlation_id = "corr-1"
        self.reply_to = "reply-queue"
        self.channel = MagicMock()
        self.channel.default_exchange.publish = publish or AsyncMock()

    def process(self, requeue: bool = True) -> _Ctx:
        return _Ctx()


def _published(message: FakeMessage) -> tuple[dict, str]:
    args, kwargs = message.channel.default_exchange.publish.call_args
    return json.loads(args[0].body), kwargs["routing_key"]


def _ok(text: str = "ans", latex: str | None = None) -> SolverResult:
    return SolverResult(solution_text=text, latex_source=latex, model_used="m", tokens_used=12)


@pytest.fixture
def solve() -> AsyncMock:
    mock = AsyncMock(return_value=_ok())
    with patch.object(worker.solver, "solve", mock):
        yield mock


@pytest.fixture
def render() -> AsyncMock:
    mock = AsyncMock(return_value="http://r/x.png")
    with patch.object(worker, "render_latex", mock):
        yield mock


@pytest.fixture
def save() -> AsyncMock:
    mock = AsyncMock(return_value=77)
    with patch.object(worker, "save_solution", mock):
        yield mock


@pytest.mark.asyncio
async def test_success_saves_and_replies(solve: AsyncMock, save: AsyncMock) -> None:
    solve.return_value = _ok("ans", latex="x")
    render = AsyncMock(return_value="http://r/x.png")
    message = FakeMessage({"user_id": 5, "input_type": "text", "content": "2+2", "lang": "ru"})
    with patch.object(worker, "render_latex", render):
        await worker.process_task(message)

    assert solve.await_args.args == ("2+2", None, "ru")
    render.assert_awaited_once_with("x")
    assert save.await_args.kwargs == {
        "user_id": 5,
        "input_type": "text",
        "input_text": "2+2",
        "solution_text": "ans",
        "model": "m",
        "tokens": 12,
    }
    body, routing_key = _published(message)
    assert body == {"solution_id": 77, "solution_text": "ans", "render_url": "http://r/x.png"}
    assert routing_key == "reply-queue"


@pytest.mark.asyncio
async def test_no_latex_means_no_render_and_null_url(
    solve: AsyncMock, render: AsyncMock, save: AsyncMock
) -> None:
    solve.return_value = _ok("plain")
    message = FakeMessage({"user_id": 1, "input_type": "text", "content": "hi"})
    await worker.process_task(message)
    render.assert_not_awaited()
    body, _ = _published(message)
    assert body["render_url"] is None
    assert solve.await_args.args[2] == "uz"  # default language


@pytest.mark.asyncio
async def test_image_is_decoded_and_input_text_is_truncated(
    solve: AsyncMock, render: AsyncMock, save: AsyncMock
) -> None:
    image = b"\xff\xd8jpeg-bytes"
    long_text = "a" * 600
    message = FakeMessage(
        {
            "user_id": 2,
            "input_type": "photo",
            "content": long_text,
            "image_b64": base64.b64encode(image).decode(),
        }
    )
    await worker.process_task(message)
    assert solve.await_args.args == (long_text, image, "uz")
    assert save.await_args.kwargs["input_text"] == "a" * 500


@pytest.mark.asyncio
async def test_solver_error_replies_with_error_payload(
    solve: AsyncMock, render: AsyncMock, save: AsyncMock
) -> None:
    solve.side_effect = RuntimeError("boom")
    message = FakeMessage({"user_id": 3, "input_type": "text", "content": "x"})
    await worker.process_task(message)
    body, routing_key = _published(message)
    assert body == {
        "error": "boom",
        "solution_text": "❌ Yechimda xatolik yuz berdi.",
        "solution_id": 0,
    }
    assert routing_key == "reply-queue"
    save.assert_not_awaited()


@pytest.mark.asyncio
async def test_publish_failure_is_swallowed(
    solve: AsyncMock, render: AsyncMock, save: AsyncMock
) -> None:
    message = FakeMessage(
        {"user_id": 4, "input_type": "text", "content": "x"},
        publish=AsyncMock(side_effect=OSError("broker down")),
    )
    await worker.process_task(message)  # must not raise


@pytest.mark.asyncio
async def test_fallback_uses_next_solver_after_failure() -> None:
    chain = FallbackSolver.__new__(FallbackSolver)
    first = AsyncMock()
    first.solve = AsyncMock(side_effect=RuntimeError("quota"))
    second = AsyncMock()
    second.solve = AsyncMock(return_value=_ok("second"))
    chain._solvers = [first, second]
    result = await FallbackSolver.solve(chain, "q")
    assert result.solution_text == "second"


@pytest.mark.asyncio
async def test_fallback_raises_when_all_fail() -> None:
    chain = FallbackSolver.__new__(FallbackSolver)
    only = AsyncMock()
    only.solve = AsyncMock(side_effect=RuntimeError("down"))
    chain._solvers = [only]
    with pytest.raises(RuntimeError, match=r"All solvers failed\. Last error: down"):
        await FallbackSolver.solve(chain, "q")


def test_claude_extracts_display_latex_blocks() -> None:
    solver = ClaudeSolver()
    assert solver._extract_latex("a $$x^2$$ b $$y$$") == "x^2\n\ny"
    assert solver._extract_latex("no math here") is None


@pytest.mark.asyncio
async def test_save_solution_inserts_and_returns_id() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={"id": 9})
    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    with patch.object(worker, "get_pool", AsyncMock(return_value=pool)):
        solution_id = await worker.save_solution(1, "text", "in", "out", "m", 3)
    assert solution_id == 9
    sql = conn.fetchrow.await_args.args[0]
    assert "INSERT INTO solutions" in sql
    assert conn.fetchrow.await_args.args[1:] == (1, "text", "in", "out", "m", 3)
