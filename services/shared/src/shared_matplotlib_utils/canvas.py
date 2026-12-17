"""Fonts and figures for the panel pictures.

Each picture is a Figure plus FigureCanvasAgg. pyplot keeps process-wide
state, so these figures stay local to the call that draws them.
"""

from io import BytesIO
from typing import Any

from matplotlib import patheffects
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image
from PIL.Image import Image as PilImage

from shared_constants import (
    FONT_FAMILY,
    FONT_FAMILY_MONO,
    FONT_WEIGHT,
    IMAGE_DPI,
    IMAGE_HEIGHT,
    IMAGE_WIDTH,
)

FONT: dict[str, Any] = dict(fontweight=FONT_WEIGHT, fontfamily=FONT_FAMILY)
FONT_MONO: dict[str, Any] = dict(fontweight=FONT_WEIGHT, fontfamily=FONT_FAMILY_MONO)
OUTLINE = patheffects.withStroke(linewidth=4, foreground="w")
BBOX = dict(pad=2, facecolor="black")


def new_figure(
    width: int = IMAGE_WIDTH, height: int = IMAGE_HEIGHT, dpi: float = IMAGE_DPI
) -> tuple[Figure, Axes]:
    """A figure of width by height pixels, with one axes."""

    fig = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.subplots(1, 1)
    return fig, ax


def figure_image(fig: Figure) -> PilImage:
    """Rasterize a figure to a PIL image at the figure's own dpi."""

    buf = BytesIO()
    fig.savefig(buf, dpi=fig.dpi)
    buf.seek(0)
    return Image.open(buf)
