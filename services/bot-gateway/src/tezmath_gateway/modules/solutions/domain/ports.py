from typing import Any, Protocol

SOLVER_MODEL = "claude-sonnet-4-6"
SOLVER_MAX_TOKENS = 8192


class SolutionStore(Protocol):
    async def save(
        self,
        *,
        user_id: int,
        input_type: str,
        input_text: str,
        solution_text: str,
        model_used: str,
        tokens_used: int,
    ) -> int: ...

    async def rate(self, solution_id: int, user_id: int, stars: int) -> None: ...

    async def history(self, user_id: int, limit: int) -> list[dict[str, Any]]: ...

    async def user_stats(self, user_id: int) -> dict[str, Any]: ...


class Solver(Protocol):
    async def complete(self, *, system: str, messages: list[dict[str, Any]]) -> tuple[str, int]:
        """Return (solution_text, total_tokens)."""
        ...
