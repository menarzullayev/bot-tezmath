import json
import uuid
from dataclasses import dataclass

QUEUE_NAME = "notification.broadcast"


class EmptyMessageError(Exception):
    """A broadcast without text is rejected before it reaches the queue."""


@dataclass(frozen=True)
class BroadcastJob:
    job_id: str
    message: str
    target: str

    @classmethod
    def new(cls, message: str, target: str) -> BroadcastJob:
        if not message.strip():
            raise EmptyMessageError(message)
        return cls(job_id=str(uuid.uuid4()), message=message, target=target)

    def to_body(self) -> bytes:
        return json.dumps(
            {"job_id": self.job_id, "message": self.message, "target": self.target}
        ).encode()
