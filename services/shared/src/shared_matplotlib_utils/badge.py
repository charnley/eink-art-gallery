"""The corner time tag.

The tag box follows the font em box, so digits with no descenders sit high and
the black bar looks heavier underneath. After drawing, paint the missing rows
above the white ink so the padding matches.
"""

from datetime import datetime

import numpy as np
from matplotlib.axes import Axes
from PIL import Image
from PIL.Image import Image as PilImage
from shared_constants import DATE_FORMAT_SHORT

from .canvas import BBOX, FONT_MONO
from .layout import FontMetrics


def draw_date(ax: Axes, moment: datetime, width: int, dpi: int) -> None:
    """Draw the time tag on the bottom-right corner of the axes.

    The label is DATE_FORMAT_SHORT in the mono font, sized to about 15% of
    the panel width. The box follows the font em box; balance_date evens
    the padding after the picture is rasterized.
    """

    label = moment.strftime(DATE_FORMAT_SHORT)
    metrics = FontMetrics(FONT_MONO, linespacing=1.0, dpi=dpi)
    size = metrics.size_for_width(label, 0.15 * width)
    ax.text(
        1.0,
        0,
        label,
        va="center",
        ha="right",
        bbox=BBOX,
        color="white",
        fontsize=size,
        **FONT_MONO,
    )


def balance_date(image: PilImage) -> PilImage:
    """Paint black rows above the time tag until the padding matches below the digits.

    Digits have no descenders, so the white ink sits high in the em box and
    the bar looks heavier underneath. The search stays in the bottom-right
    of the image. An image with no badge, or a badge whose pads already
    match, is returned unchanged.
    """

    arr = np.array(image)
    if arr.ndim != 3 or arr.shape[2] < 3:
        return image

    height, width = arr.shape[:2]
    dark = (arr[:, :, 0] < 40) & (arr[:, :, 1] < 40) & (arr[:, :, 2] < 40)
    y0 = int(height * 0.55)
    x0 = int(width * 0.45)
    rows = np.flatnonzero(dark[y0:, x0:].any(axis=1))
    if len(rows) == 0:
        return image

    gaps = np.flatnonzero(np.diff(rows) > 2)
    badge_rows = rows[gaps[-1] + 1 :] if len(gaps) else rows
    top = int(badge_rows.min() + y0)
    bottom = int(badge_rows.max() + y0)
    cols = np.flatnonzero(dark[top : bottom + 1, x0:].any(axis=0))
    if len(cols) == 0:
        return image

    left = int(cols.min() + x0)
    right = int(cols.max() + x0)
    badge = arr[top : bottom + 1, left : right + 1]
    ink = np.flatnonzero((badge[:, :, 0] > 180).any(axis=1))
    if len(ink) == 0:
        return image

    extra = int(badge.shape[0] - 1 - ink.max()) - int(ink.min())
    if extra <= 0:
        return image

    painted = arr.copy()
    new_top = max(0, top - extra)
    painted[new_top:top, left : right + 1] = (0, 0, 0, 255) if arr.shape[2] == 4 else (0, 0, 0)
    return Image.fromarray(painted, mode=image.mode)
