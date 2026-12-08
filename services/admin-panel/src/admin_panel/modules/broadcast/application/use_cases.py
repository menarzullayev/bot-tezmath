from typing import Protocol

from admin_panel.modules.broadcast.domain.job import BroadcastJob


class Publisher(Protocol):
    async def publish(self, job: BroadcastJob) -> None: ...


async def queue_broadcast(publisher: Publisher, job: BroadcastJob) -> str:
    await publisher.publish(job)
    return job.job_id
