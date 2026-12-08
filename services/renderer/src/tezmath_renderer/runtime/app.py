import logging

from fastapi import FastAPI

from tezmath_renderer.presentation.api.render import router

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="TezMath Renderer", version="1.0.0")
app.include_router(router)
