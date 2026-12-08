"""Use case: render LaTeX to PNG and publish it under a fresh name."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class RenderedImage:
    url: str
    filename: str


def render_and_store(
    latex_source: str,
    dpi: int,
    fontsize: int,
    *,
    render: Callable[[str, int, int], bytes],
    upload: Callable[[bytes, str], str],
) -> RenderedImage:
    png_data = render(latex_source, dpi, fontsize)
    filename = f"{uuid.uuid4()}.png"
    url = upload(png_data, filename)
    return RenderedImage(url=url, filename=filename)
