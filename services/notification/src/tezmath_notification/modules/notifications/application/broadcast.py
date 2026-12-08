"""Use case: send one broadcast job to every recipient in batches and count the results."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from tezmath_notification.modules.notifications.domain.broadcast import BATCH_SIZE, batches

logger = logging.getLogger(__name__)


async def run_broadcast(
    body: bytes,
    *,
    load_recipients: Callable[[], Awaitable[list[int]]],
    send: Callable[[int, str], Awaitable[bool]],
    delay: float,
) -> None:
    payload = json.loads(body)
    text = payload["message"]
    job_id = payload["job_id"]

    user_ids = await load_recipients()
    logger.info(f"Broadcast job={job_id}: sending to {len(user_ids)} users")

    sent = 0
    failed = 0
    for batch in batches(user_ids, BATCH_SIZE):
        results = await asyncio.gather(*[send(uid, text) for uid in batch])
        sent += sum(results)
        failed += sum(1 for r in results if not r)
        await asyncio.sleep(delay)

    logger.info(f"Broadcast job={job_id} done: sent={sent} failed={failed}")
