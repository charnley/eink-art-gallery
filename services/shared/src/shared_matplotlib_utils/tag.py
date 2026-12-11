"""The corner tag: white text on a black box, on the axes' bottom-right corner."""

from datetime import datetime

from matplotlib.axes import Axes
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from matplotlib.textpath import TextPath
from matplotlib.transforms import IdentityTransform

from shared_constants import DATE_FORMAT_SHORT

from .canvas import FONT_MONO
from .layout import get_metrics

TAG_WIDTH = 0.15  # width of a date-sized label, as a share of the panel width
TAG_PAD = 0.35  # black margin around the text, as a share of the line height
TAG_LINE_GAP = 1.5  # distance between lines, as a share of the capital letter height
POINTS_PER_INCH = 72


def draw_tag(ax: Axes, text: str, width: int) -> None:
    """Draw text in a black box on the bottom-right corner of the axes.

    The type size is fixed: a date label spans TAG_WIDTH of the panel width.
    The box is fitted to the ink of the text, so the margin is even on all
    sides. It sits on the axes corner, inset from the figure edge by the
    subplot margin, with its vertical center on the axes baseline.
    """

    fig = ax.figure
    dpi = fig.dpi
    sample = datetime.now().strftime(DATE_FORMAT_SHORT)
    size = get_metrics(FONT_MONO, 1.0, dpi).size_for_width(sample, TAG_WIDTH * width)
    props = FontProperties(family=FONT_MONO["fontfamily"], weight=FONT_MONO["fontweight"])
    px = dpi / POINTS_PER_INCH  # points to pixels

    def ink(line: str):
        return TextPath((0, 0), line, size=size, prop=props).get_extents()

    lines = text.split("\n")
    step = TAG_LINE_GAP * ink("H").height * px
    baselines = [(len(lines) - 1 - i) * step for i in range(len(lines))]
    extents = [ink(line) for line in lines]
    bottom = min(base + e.y0 * px for base, e in zip(baselines, extents))
    top = max(base + e.y1 * px for base, e in zip(baselines, extents))
    ink_width = max(e.width for e in extents) * px
    pad = TAG_PAD * (top - bottom) / len(lines)

    box_width = ink_width + 2 * pad
    box_height = top - bottom + 2 * pad
    # Axes corner in pixels. The right edge of the box lands there, and the
    # box is centered on the axes baseline so it hangs into the margin.
    axes = ax.get_position()
    box_left = axes.x1 * fig.bbox.width - box_width
    box_bottom = axes.y0 * fig.bbox.height - box_height / 2
    box = Rectangle(
        (box_left, box_bottom),
        box_width,
        box_height,
        facecolor="black",
        edgecolor="none",
        transform=IdentityTransform(),
        clip_on=False,
        zorder=9,
    )
    ax.add_patch(box)
    for line, base, e in zip(lines, baselines, extents):
        ax.text(
            box_left + box_width - pad - e.x1 * px,  # right-align the ink
            box_bottom + pad - bottom + base,
            line,
            ha="left",
            va="baseline",
            color="white",
            fontsize=size,
            transform=IdentityTransform(),
            clip_on=False,
            zorder=10,
            **FONT_MONO,
        )
