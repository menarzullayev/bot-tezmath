from fastapi import APIRouter

router = APIRouter()


@router.get("/status")
async def webhook_status() -> dict[str, str]:
    return {"status": "ok"}
