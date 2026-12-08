import logging
from typing import Any

from tezmath_gateway.modules.solutions.domain.ports import SOLVER_MODEL, SolutionStore, Solver
from tezmath_gateway.modules.solutions.domain.prompts import (
    SYSTEM_PROMPT_RU,
    SYSTEM_PROMPT_UZ,
    _build_messages,
)

logger = logging.getLogger(__name__)


async def publish_solver_task(
    store: SolutionStore,
    solver: Solver,
    *,
    user_id: int,
    telegram_id: int,
    input_type: str,
    content: str,
    lang: str,
    image_data: bytes | None = None,
    chat_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    system = SYSTEM_PROMPT_UZ if lang == "uz" else SYSTEM_PROMPT_RU
    messages = _build_messages(
        history=chat_history or [],
        current_text=content,
        current_image=image_data,
        lang=lang,
    )

    solution_text, tokens = await solver.complete(system=system, messages=messages)
    logger.info(
        "Claude solved: user=%d tokens=%d context_msgs=%d",
        telegram_id,
        tokens,
        len(chat_history or []),
    )

    solution_id = await store.save(
        user_id=user_id,
        input_type=input_type,
        input_text=content[:500],
        solution_text=solution_text,
        model_used=SOLVER_MODEL,
        tokens_used=tokens,
    )
    return {"solution_id": solution_id, "solution_text": solution_text, "render_url": None}
