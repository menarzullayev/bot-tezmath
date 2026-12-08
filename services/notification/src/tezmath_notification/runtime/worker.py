import asyncio
import logging

import aio_pika
from aio_pika.abc import AbstractIncomingMessage

from tezmath_notification.modules.notifications.application.broadcast import run_broadcast
from tezmath_notification.modules.notifications.domain.broadcast import (
    BROADCAST_QUEUE,
    DELAY_BETWEEN_BATCHES,
)
from tezmath_notification.modules.notifications.infrastructure.recipients import (
    fetch_recipient_ids,
)
from tezmath_notification.modules.notifications.infrastructure.telegram import (
    send_message as telegram_send,
)
from tezmath_notification.shared.config import get_settings
from tezmath_notification.shared.db import get_pool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()
TELEGRAM_API = f"https://api.telegram.org/bot{settings.bot_token}"


async def send_message(telegram_id: int, text: str) -> bool:
    return await telegram_send(TELEGRAM_API, settings.bot_token, telegram_id, text)


async def _load_recipients() -> list[int]:
    return await fetch_recipient_ids(await get_pool())


async def process_broadcast(message: AbstractIncomingMessage) -> None:
    async with message.process():
        await run_broadcast(
            message.body,
            load_recipients=_load_recipients,
            send=send_message,
            delay=DELAY_BETWEEN_BATCHES,
        )


async def main() -> None:
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=1)

    queue = await channel.declare_queue(BROADCAST_QUEUE, durable=True)
    await queue.consume(process_broadcast)

    logger.info("Notification worker started")
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
