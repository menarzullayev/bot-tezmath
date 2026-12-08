import logging

import aio_pika

from admin_panel.modules.broadcast.domain.job import QUEUE_NAME, BroadcastJob
from admin_panel.shared.config import get_broadcast_settings

logger = logging.getLogger(__name__)


class RabbitBroadcastPublisher:
    async def publish(self, job: BroadcastJob) -> None:
        connection = await aio_pika.connect_robust(get_broadcast_settings().rabbitmq_url)
        async with connection:
            channel = await connection.channel()
            await channel.declare_queue(QUEUE_NAME, durable=True)
            await channel.default_exchange.publish(
                aio_pika.Message(
                    body=job.to_body(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                routing_key=QUEUE_NAME,
            )
