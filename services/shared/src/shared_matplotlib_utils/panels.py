"""The pictures this package actually draws: text, a 404, and a wifi code."""

import re
from datetime import datetime
from typing import Any, Callable, Literal

import numpy as np
import qrcode  # type: ignore[import-untyped]
from matplotlib.figure import Figure
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from PIL.Image import Image as PilImage

from shared_constants import DATE_FORMAT_SHORT, IMAGE_DPI, IMAGE_HEIGHT, IMAGE_WIDTH

from .canvas import FONT, FONT_MONO, figure_image, new_figure
from .layout import Box, FontMetrics, Placement, fit_columns, fit_poster, get_metrics
from .tag import draw_tag

# Poster: a centered block. A long line may wrap only while the type is still
# below a comfortable size and the block is using less than half the box.
POSTER_WIDTH = 0.62
POSTER_HEIGHT = 0.84
POSTER_HEIGHT_WITH_DATE = 0.68
POSTER_LEADING = 1.22
COMFORTABLE_SIZE = 0.052

# Columns: left-aligned text, as written. The line cap stops a short list
# from becoming a billboard.
COLUMN_WIDTH = 0.76
COLUMN_LEFT = 0.09
COLUMN_LEADING = 1.34
COLUMN_MAX_LINE = 0.20
BAND = (0.08, 0.92)
BAND_WITH_DATE = (0.20, 0.92)


def text_lines(text: str, max_blank_run: int = 1) -> list[str]:
    """Newlines are the lines. Runs of blank lines collapse to max_blank_run."""

    lines: list[str] = []
    blank_run = 0
    for line in text.splitlines():
        line = line.strip()
        blank_run = 0 if line else blank_run + 1
        if line or blank_run <= max_blank_run:
            lines.append(line)
    start = next((i for i, line in enumerate(lines) if line), len(lines))
    end = next((i for i in range(len(lines), start, -1) if lines[i - 1]), start)
    return lines[start:end]


def split_sentences(text: str) -> str:
    """Put each sentence on its own line and keep a blank line the author wrote."""

    lines: list[str] = []
    for line in text_lines(text, max_blank_run=2):
        sentences = [part.strip() for part in re.split(r"(?<=\.)", line)]
        lines.extend([part for part in sentences if part] or [""])
    return "\n".join(lines)


def _render(
    width: int,
    height: int,
    with_date: bool,
    draw: Callable[[Figure], None],
    tag: str | None = None,
) -> PilImage:
    """Make a blank figure, let draw fill it, add the corner tag, and rasterize.

    The tag is the given text, or the current date when with_date is set.
    """

    fig, ax = new_figure(width=width, height=height)
    ax.axis("off")
    draw(fig)
    if tag is None and with_date:
        tag = datetime.now().strftime(DATE_FORMAT_SHORT)
    if tag:
        draw_tag(ax, tag, width)
    return figure_image(fig)


def place_poster(
    lines: list[str], font: dict[str, Any], width: int, height: int, with_date: bool
) -> Placement:
    """Where the centered poster text goes."""

    metrics = get_metrics(font, POSTER_LEADING, IMAGE_DPI)
    height_fraction = POSTER_HEIGHT_WITH_DATE if with_date else POSTER_HEIGHT
    box = Box(POSTER_WIDTH * width, height_fraction * height)
    return fit_poster(lines, metrics, box, grow_up_to=COMFORTABLE_SIZE * height)


def place_columns(
    lines: list[str],
    metrics: FontMetrics,
    width: int,
    height: int,
    with_date: bool,
    columns: int | Literal["auto"],
) -> Placement:
    """Where the column text goes."""

    band = BAND_WITH_DATE if with_date else BAND
    box = Box(COLUMN_WIDTH * width, (band[1] - band[0]) * height)
    max_size = metrics.size_for_line(height, COLUMN_MAX_LINE)
    return fit_columns(lines, metrics, box, columns=columns, max_size=max_size)


def _poster(
    text: str, font: dict[str, Any], width: int, height: int, with_date: bool, split_on_dot: bool
) -> PilImage:
    """Centered poster. split_on_dot puts each sentence on its own line."""

    lines = text_lines(split_sentences(text) if split_on_dot else text, max_blank_run=2)

    def draw(fig: Figure) -> None:
        if not lines:
            return
        placed = place_poster(lines, font, width, height, with_date)
        fig.text(
            0.5,
            0.5,
            "\n".join(placed.rows[0]),
            ha="center",
            va="center",
            multialignment="center",
            fontsize=placed.size,
            linespacing=POSTER_LEADING,
            **font,
        )

    return _render(width, height, with_date, draw)


def _columns(
    text: str,
    font: dict[str, Any],
    width: int,
    height: int,
    with_date: bool,
    columns: int | Literal["auto"],
) -> PilImage:
    """Left-aligned lines, drawn as written, one text block per column."""

    lines = text_lines(text, max_blank_run=1)

    def draw(fig: Figure) -> None:
        if not lines:
            return
        metrics = get_metrics(font, COLUMN_LEADING, IMAGE_DPI)
        placed = place_columns(lines, metrics, width, height, with_date, columns)

        # Center the stack vertically, but keep it in the band (clear of the date).
        band = BAND_WITH_DATE if with_date else BAND
        block = metrics.block_height(max(len(rows) for rows in placed.rows), placed.size) / height
        top = min(band[1], max(0.5 + block / 2, band[0] + block))

        column_width = (
            COLUMN_WIDTH * width - placed.gutter * (placed.columns - 1)
        ) / placed.columns
        pitch = (column_width + placed.gutter) / width
        for index, rows in enumerate(placed.rows):
            fig.text(
                COLUMN_LEFT + index * pitch,
                top,
                "\n".join(rows),
                ha="left",
                va="top",
                fontsize=placed.size,
                linespacing=COLUMN_LEADING,
                clip_on=False,
                **font,
            )

    return _render(width, height, with_date, draw)


def get_basic_text(
    text: str,
    with_date: bool = True,
    font: dict | None = None,
    width: int = IMAGE_WIDTH,
    height: int = IMAGE_HEIGHT,
    split_on_dot: bool = True,
    columns: int | Literal["auto"] | None = None,
) -> PilImage:
    """Centered text, or left-aligned lines when columns is given.

    Centered text puts each sentence on its own line unless split_on_dot is
    false. Column text is drawn as written: newlines are the lines and a
    blank line is a gap. columns is a count from 1 to MAX_COLUMNS, or "auto"
    to let the text pick.
    """

    font = FONT if font is None else font
    if columns is None:
        return _poster(text, font, width, height, with_date, split_on_dot)
    return _columns(text, font, width, height, with_date, columns)


def get_basic_404(reason, width: int = IMAGE_WIDTH, height: int = IMAGE_HEIGHT) -> PilImage:
    """A large mono 404, with reason in the corner tag.

    reason None is the current time. Any other reason gets one line per sentence.
    """

    if reason is None:
        reason = datetime.now().strftime(DATE_FORMAT_SHORT)
    sentences = [part.strip() for part in str(reason).split(".")]
    tag = ".\n".join(sentences).strip()

    def draw(fig: Figure) -> None:
        size = get_metrics(FONT_MONO, 1.0, IMAGE_DPI).size_for_width("404", 0.35 * width)
        fig.text(0.5, 0.55, "404", va="center", ha="center", fontsize=size, **FONT_MONO)

    return _render(width, height, False, draw, tag=tag)


def generate_wifi_qrcode(ssid: str, password: str, wifi_type: str = "WPA") -> PilImage:
    """A QR image whose payload is a WIFI: join string for ssid and password."""

    payload = f"WIFI:T:{wifi_type};S:{ssid};P:{password};;"
    code = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=8,
        border=4,
    )
    code.add_data(payload)
    code.make(fit=True)
    image = code.make_image(fill_color="black", back_color="white")
    return image.convert("RGBA")


def get_basic_wifi(
    wifi_name,
    wifi_password,
    wifi_type: str = "WPA",
    width: int = IMAGE_WIDTH,
    height: int = IMAGE_HEIGHT,
) -> PilImage:
    """A panel with the wifi QR code centered."""

    fig, ax = new_figure(width=width, height=height)
    qr_image = generate_wifi_qrcode(wifi_name, wifi_password, wifi_type=wifi_type)
    imagebox = OffsetImage(np.asarray(qr_image), zoom=1.0)
    imagebox.image.axes = ax
    ax.add_artist(
        AnnotationBbox(imagebox, (0.5, 0.5), xycoords="axes fraction", bboxprops={"lw": 0})
    )
    ax.axis("off")
    return figure_image(fig)
