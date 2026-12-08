import io

import matplotlib
import matplotlib.pyplot as plt

from tezmath_renderer.modules.rendering.domain.latex import figure_height, wrap_source

matplotlib.use("Agg")


def latex_to_png(latex_source: str, dpi: int = 150, fontsize: int = 14) -> bytes:
    fig, ax = plt.subplots(figsize=(10, figure_height(latex_source)))
    ax.axis("off")
    ax.text(
        0.5,
        0.5,
        wrap_source(latex_source),
        ha="center",
        va="center",
        fontsize=fontsize,
        transform=ax.transAxes,
        usetex=False,
    )
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf.read()
