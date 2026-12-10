import asyncio
import base64
import contextlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

import aio_pika
import sqlalchemy as sa
from aio_pika.abc import AbstractIncomingMessage

from tezmath_ai_solver.modules.solving.application.fallback import FallbackSolver
from tezmath_ai_solver.modules.solving.infrastructure.claude import ClaudeSolver
from tezmath_ai_solver.modules.solving.infrastructure.renderer_client import render_latex
from tezmath_ai_solver.runtime import health
from tezmath_ai_solver.shared import db, observability
from tezmath_ai_solver.shared.config import get_settings
from tezmath_ai_solver.shared.db import get_engine
from tezmath_ai_solver.shared.schema import solutions

observability.configure_logging()
logger = logging.getLogger(__name__)

SOLVER_QUEUE = "solver.tasks"


settings = get_settings()
observability.init_sentry(
    settings.sentry_dsn,
    secrets=(
        settings.anthropic_api_key,
        settings.openai_api_key,
        settings.gemini_api_key,
        settings.database_url,
        settings.rabbitmq_url,
        settings.redis_url,
        settings.s3_secret_key,
    ),
)
# GPT-4o and Gemini providers never existed in this repo; their optional branch was dead code
solver = FallbackSolver([ClaudeSolver()])


async def save_solution(
    user_id: int, input_type: str, input_text: str, solution_text: str, model: str, tokens: int
) -> int:
    engine = await get_engine()
    async with engine.begin() as conn:
        result = await conn.execute(
            sa.insert(solutions).values(
                user_id=user_id,
                input_type=input_type,
                input_text=input_text,
                solution_text=solution_text,
                model_used=model,
                tokens_used=tokens,
                created_at=datetime.now(UTC),
            )
        )
        pk = result.inserted_primary_key
        if not pk or pk[0] is None:
            raise RuntimeError("solutions insert returned no id")
        return int(pk[0])


async def process_task(message: AbstractIncomingMessage) -> None:
    async with message.process(requeue=True):
        try:
            payload: dict[str, Any] = json.loads(message.body)
            user_id = payload["user_id"]
            lang = payload.get("lang", "uz")
            input_type = payload["input_type"]
            content = payload.get("content", "")
            image_data: bytes | None = None

            if payload.get("image_b64"):
                image_data = base64.b64decode(payload["image_b64"])

            logger.info(f"Processing task for user_id={user_id} type={input_type}")

            result = await solver.solve(content, image_data, lang)

            render_url: str | None = None
            if result.latex_source:
                render_url = await render_latex(result.latex_source)

            solution_id = await save_solution(
                user_id=user_id,
                input_type=input_type,
                input_text=content[:500],
                solution_text=result.solution_text,
                model=result.model_used,
                tokens=result.tokens_used,
            )

            response = {
                "solution_id": solution_id,
                "solution_text": result.solution_text,
                "render_url": render_url,
            }

            channel: Any = message.channel
            await channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps(response).encode(),
                    correlation_id=message.correlation_id,
                ),
                routing_key=message.reply_to,
            )

            logger.info(
                f"Task done: solution_id={solution_id} model={result.model_used} "
                f"tokens={result.tokens_used}"
            )

        except Exception as e:
            logger.error(f"Task processing error: {e}", exc_info=True)
            error_response = {
                "error": str(e),
                "solution_text": "❌ Yechimda xatolik yuz berdi.",
                "solution_id": 0,
            }
            with contextlib.suppress(Exception):
                error_channel: Any = message.channel
                await error_channel.default_exchange.publish(
                    aio_pika.Message(
                        body=json.dumps(error_response).encode(),
                        correlation_id=message.correlation_id,
                    ),
                    routing_key=message.reply_to,
                )


async def main() -> None:
    runner = await health.start_probes(settings.health_port)
    heartbeat = asyncio.create_task(
        health.heartbeat_loop(
            settings.hc_ping_key or None, settings.hc_slug, check_db=db.check_live
        )
    )
    logger.info("AI Solver worker starting...")

    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=4)

    queue = await channel.declare_queue(SOLVER_QUEUE, durable=True)
    await queue.consume(process_task)

    logger.info(f"Listening on queue '{SOLVER_QUEUE}'")
    try:
        await asyncio.Future()  # run forever
    finally:
        if heartbeat is not None:
            await health.stop_heartbeat(heartbeat)
        if runner is not None:
            await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
