"""Fallback chain: try each solver in order, return the first success."""

import logging

from tezmath_ai_solver.modules.solving.domain.result import BaseSolver, SolverResult

logger = logging.getLogger(__name__)


class FallbackSolver(BaseSolver):
    def __init__(self, solvers: list[BaseSolver]) -> None:
        self._solvers: list[BaseSolver] = list(solvers)

    async def solve(
        self,
        problem_text: str,
        image_data: bytes | None = None,
        lang: str = "uz",
    ) -> SolverResult:
        last_error: Exception | None = None

        for solver in self._solvers:
            try:
                result = await solver.solve(problem_text, image_data, lang)
                return result
            except Exception as e:
                logger.warning(f"{solver.__class__.__name__} failed: {e}, trying next...")
                last_error = e

        raise RuntimeError(f"All solvers failed. Last error: {last_error}")
