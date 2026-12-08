import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from admin_panel.modules.broadcast.application.use_cases import queue_broadcast
from admin_panel.modules.broadcast.domain.job import BroadcastJob, EmptyMessageError
from admin_panel.modules.broadcast.infrastructure.publisher import RabbitBroadcastPublisher
from admin_panel.presentation.deps import verify_token

router = APIRouter(dependencies=[Depends(verify_token)])
logger = logging.getLogger(__name__)


class BroadcastRequest(BaseModel):
    message: str
    target: str = "all"  # all | premium | free


@router.post("")
async def send_broadcast(req: BroadcastRequest) -> dict[str, str]:
    try:
        job = BroadcastJob.new(req.message, req.target)
    except EmptyMessageError:
        raise HTTPException(status_code=400, detail="Message cannot be empty") from None
    try:
        job_id = await queue_broadcast(RabbitBroadcastPublisher(), job)
    except Exception as exc:
        logger.error(f"Broadcast queue error: {exc}")
        raise HTTPException(status_code=500, detail="Queue error") from exc
    return {"job_id": job_id, "status": "queued"}
