import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from tezmath_renderer.modules.rendering.application.render import render_and_store
from tezmath_renderer.modules.rendering.infrastructure.latex_png import latex_to_png
from tezmath_renderer.modules.rendering.infrastructure.s3 import upload_to_s3

router = APIRouter()
logger = logging.getLogger(__name__)


class RenderRequest(BaseModel):
    latex: str
    dpi: int = 150
    fontsize: int = 14


class RenderResponse(BaseModel):
    url: str
    filename: str


@router.post("/render", response_model=RenderResponse)
async def render_endpoint(req: RenderRequest) -> RenderResponse:
    try:
        image = render_and_store(
            req.latex, req.dpi, req.fontsize, render=latex_to_png, upload=upload_to_s3
        )
        logger.info(f"Rendered: {image.filename}")
        return RenderResponse(url=image.url, filename=image.filename)
    except Exception as e:
        logger.error(f"Render error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
