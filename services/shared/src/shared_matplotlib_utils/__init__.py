import unicodedata
from datetime import datetime
from functools import cache
from io import BytesIO
from typing import Any, Callable

import numpy as np
import qrcode
from matplotlib import patheffects
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from PIL import Image
from PIL.Image import Image as PilImage
from shared_constants import (
    DATE_FORMAT_SHORT,
    FONT_FAMILY,
    FONT_FAMILY_MONO,
    FONT_WEIGHT,
    IMAGE_DPI,
    IMAGE_HEIGHT,
    IMAGE_WIDTH,
)

FONT = dict(
    fontweight=FONT_WEIGHT,
    fontfamily=FONT_FAMILY,
)

FONT_MONO = dict(
    fontweight=FONT_WEIGHT,
    fontfamily=FONT_FAMILY_MONO,
)

OUTLINE = patheffects.withStroke(linewidth=4, foreground="w")

BBOX = bbox = dict(
    pad=2,
    facecolor="black",
)

# Longest line stays near the old single-line target. Height is what stops a
# stack of line breaks from running off the panel. Below the comfortable size,
# a long line is wrapped so it can grow instead of sitting as one tiny row.
TEXT_MAX_WIDTH_FRACTION = 0.62
TEXT_MAX_HEIGHT_FRACTION = 0.84
TEXT_MAX_HEIGHT_FRACTION_WITH_DATE = 0.68
TEXT_LINE_SPACING = 1.22
COMFORTABLE_FONT_PER_PIXEL = 0.052
# A wrapped row shorter than this, relative to its sibling rows, is a leftover word.
MIN_WRAPPED_ROW_RATIO = 0.58
MAX_CONSECUTIVE_BLANK_LINES = 2


def calculate_font_size(width, height, text, font, target_pct=0.60):

    (fig, ax) = get_figure(width=width, height=height)

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    lines = text.splitlines() or [""]
    initial_fontsize = 50

    longest_line = max(lines, key=len)
    text_obj = ax.text(0, 0, longest_line, fontsize=initial_fontsize, **font)

    bbox = text_obj.get_window_extent(renderer=renderer)
    text_width_px = bbox.width

    target_width_px = target_pct * width
    font_size = initial_fontsize * target_width_px / text_width_px if text_width_px else initial_fontsize

    close(fig)

    return font_size


def prepare_display_text(text: str, split_on_dot: bool = True) -> str:
    """Keep blank lines, and optionally put each sentence on its own line."""

    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text or not split_on_dot:
        return text

    lines_out: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            lines_out.append("")
            continue

        pieces = stripped.split(".")
        trailing_dot = stripped.endswith(".")
        if trailing_dot:
            pieces = pieces[:-1]

        for index, piece in enumerate(pieces):
            piece = piece.strip()
            if not piece:
                continue
            if index < len(pieces) - 1 or trailing_dot:
                lines_out.append(f"{piece}.")
            else:
                lines_out.append(piece)

    collapsed: list[str] = []
    blank_run = 0
    for line in lines_out:
        if line == "":
            blank_run += 1
            if blank_run <= MAX_CONSECUTIVE_BLANK_LINES:
                collapsed.append("")
            continue
        blank_run = 0
        collapsed.append(line)

    return "\n".join(collapsed).strip("\n")


def _font_properties(font: dict[Any, Any], size: float) -> FontProperties:
    return FontProperties(
        family=font.get("fontfamily"),
        weight=font.get("fontweight"),
        size=size,
    )


def _text_width(renderer, text: str, props: FontProperties) -> float:
    if not text:
        return 0.0
    width, _height, _descent = renderer.get_text_width_height_descent(text, props, False)
    return width


def _break_token(token: str, measure: Callable[[str], float], max_width: float) -> list[str]:
    if measure(token) <= max_width:
        return [token]

    parts: list[str] = []
    current = ""
    for char in token:
        trial = f"{current}{char}"
        if current and measure(trial) > max_width:
            parts.append(current)
            current = char
        else:
            current = trial
    if current:
        parts.append(current)
    return parts or [token]


def _wrap_line(line: str, measure: Callable[[str], float], max_width: float) -> list[str]:
    """Break one explicit line into balanced rows that stay within max_width."""

    if line.strip() == "":
        return [""]

    words = line.split()
    if not words:
        return [""]

    pieces: list[str] = []
    for word in words:
        pieces.extend(_break_token(word, measure, max_width))
    words = pieces
    if len(words) == 1:
        return words

    spans: dict[tuple[int, int], float] = {}

    def span_width(start: int, end: int) -> float:
        key = (start, end)
        cached = spans.get(key)
        if cached is None:
            cached = measure(" ".join(words[start:end]))
            spans[key] = cached
        return cached

    count = len(words)
    cost = [float("inf")] * (count + 1)
    breaks = list(range(1, count + 1)) + [count]
    cost[count] = 0.0

    for start in range(count - 1, -1, -1):
        for end in range(start + 1, count + 1):
            width = span_width(start, end)
            if width > max_width and end > start + 1:
                break
            if width > max_width:
                line_cost = (width - max_width) ** 2 * 100
            else:
                # Penalize every row, including the last, so centered lines stay even
                # instead of leaving a single word on its own.
                line_cost = (max_width - width) ** 2
            total = line_cost + cost[end]
            if total < cost[start]:
                cost[start] = total
                breaks[start] = end

    lines: list[str] = []
    index = 0
    while index < count:
        end = breaks[index]
        if end <= index:
            end = index + 1
        lines.append(" ".join(words[index:end]))
        index = end
    return lines


def _block_height(line_count: int, size: float, ref_size: float, one_line: float, advance: float) -> float:
    if line_count <= 0:
        return 0.0
    scale = size / ref_size
    if line_count == 1:
        return one_line * scale
    return (one_line + (line_count - 1) * advance) * scale


def fit_text_block(
    text: str,
    font: dict[Any, Any],
    width: int,
    height: int,
    max_width_frac: float = TEXT_MAX_WIDTH_FRACTION,
    max_height_frac: float = TEXT_MAX_HEIGHT_FRACTION,
    linespacing: float = TEXT_LINE_SPACING,
    dpi: int = IMAGE_DPI,
) -> tuple[float, str]:
    """Fit a text block to the canvas.

    Explicit lines and blank lines are kept. The font shrinks when that stack
    is too tall. A long line on a short stack is wrapped so the type can grow,
    and the wrap stops before it leaves a single short word.
    """

    if not text.strip():
        return 12.0, ""

    max_width_px = max_width_frac * width
    max_height_px = max_height_frac * height
    wrap_width_px = max(1.0, max_width_px - 2)
    comfortable = COMFORTABLE_FONT_PER_PIXEL * height

    (fig, ax) = get_figure(width=width, height=height, dpi=dpi)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ref_size = 48.0
    props = _font_properties(font, ref_size)
    width_cache: dict[str, float] = {}

    def measure_at(sample: str, size: float) -> float:
        if sample not in width_cache:
            width_cache[sample] = _text_width(renderer, sample, props)
        return width_cache[sample] * (size / ref_size)

    probe = ax.text(
        0.5,
        0.5,
        "Ag",
        horizontalalignment="center",
        verticalalignment="center",
        multialignment="center",
        fontsize=ref_size,
        linespacing=linespacing,
        **font,
    )
    fig.canvas.draw()
    one_line = probe.get_window_extent(renderer=renderer).height
    probe.set_text("Ag\nAg")
    fig.canvas.draw()
    two_lines = probe.get_window_extent(renderer=renderer).height
    advance = max(two_lines - one_line, one_line)

    lines = text.split("\n")
    content = [line for line in lines if line.strip()]
    longest = max((measure_at(line, ref_size) for line in content), default=0.0)
    if longest <= 0 or one_line <= 0:
        close(fig)
        return 12.0, text

    width_size = ref_size * wrap_width_px / longest
    stack_height = one_line if len(lines) == 1 else one_line + (len(lines) - 1) * advance
    height_size = ref_size * max_height_px / stack_height
    plain_size = max(4.0, min(width_size, height_size))

    def layout_at(size: float) -> tuple[str, bool]:
        def measure(sample: str) -> float:
            return measure_at(sample, size)

        rows: list[str] = []
        even = True
        for line in lines:
            wrapped_rows = _wrap_line(line, measure, wrap_width_px)
            filled = [row for row in wrapped_rows if row.strip()]
            if len(filled) > 1:
                widths = [measure(row) for row in filled]
                if min(widths) < MIN_WRAPPED_ROW_RATIO * max(widths):
                    even = False
            rows.extend(wrapped_rows)
        return "\n".join(rows), even

    def fits(size: float, wrapped: str) -> bool:
        rows = wrapped.split("\n")
        block_width = max((measure_at(row, size) for row in rows), default=0.0)
        block_height = _block_height(len(rows), size, ref_size, one_line, advance)
        return block_width <= max_width_px and block_height <= max_height_px

    # A long line on a short stack leaves the panel empty and the type small.
    # Wrap that line until the type is comfortable. A stack that already fills
    # the panel keeps its explicit breaks. Stop before a wrap leaves one short word.
    best_size = plain_size
    best_wrapped = text
    plain_height = _block_height(len(lines), plain_size, ref_size, one_line, advance)
    sparse = plain_height < 0.5 * max_height_px
    if plain_size < comfortable and sparse and height_size > width_size:
        low = plain_size
        high = max(plain_size, min(comfortable, ref_size * max_height_px / one_line))
        for _ in range(14):
            size = (low + high) / 2
            wrapped, even = layout_at(size)
            if even and fits(size, wrapped):
                best_size = size
                best_wrapped = wrapped
                low = size
            else:
                high = size

    def drawn_box(size: float, wrapped: str) -> tuple[float, float]:
        probe.set_fontsize(size)
        probe.set_text(wrapped)
        fig.canvas.draw()
        block = probe.get_window_extent(renderer=renderer)
        return block.width, block.height

    box_width, box_height = drawn_box(best_size, best_wrapped)
    if box_width > max_width_px or box_height > max_height_px:
        scale = min(max_width_px / box_width, max_height_px / box_height) * 0.99
        best_size = max(4.0, best_size * scale)
        if best_wrapped != text:
            best_wrapped, _even = layout_at(best_size)
        box_width, box_height = drawn_box(best_size, best_wrapped)
        if box_width > max_width_px or box_height > max_height_px:
            scale = min(max_width_px / box_width, max_height_px / box_height) * 0.99
            best_size = max(4.0, best_size * scale)

    close(fig)
    return best_size, best_wrapped


def get_figure(
    width: int = IMAGE_WIDTH, height: int = IMAGE_HEIGHT, dpi: int = IMAGE_DPI
) -> tuple[Figure, Axes]:
    # Not pyplot: it keeps global figure state and is not thread-safe
    fig = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.subplots(1, 1)
    return fig, ax


def plot_to_image(fig: Figure, dpi: int = IMAGE_DPI) -> PilImage:
    buf = BytesIO()
    fig.savefig(buf, dpi=dpi)
    buf.seek(0)
    img = Image.open(buf)
    return img


def close(fig=None):
    # Figures are not registered globally, they are freed when out of scope
    return


def _balance_time_tag(image: PilImage) -> PilImage:
    """Give the corner time tag the same black padding above the digits as below.

    The tag box follows the font's em box, so digits with no descenders sit high
    and the bar looks heavier underneath.
    """

    arr = np.array(image)
    if arr.ndim != 3 or arr.shape[2] < 3:
        return image

    height, width = arr.shape[:2]
    dark = (arr[:, :, 0] < 40) & (arr[:, :, 1] < 40) & (arr[:, :, 2] < 40)
    y0 = int(height * 0.55)
    x0 = int(width * 0.45)
    sub = dark[y0:, x0:]
    rows = np.flatnonzero(sub.any(axis=1))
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
    pad_top = int(ink.min())
    pad_bottom = int(badge.shape[0] - 1 - ink.max())
    extra = pad_bottom - pad_top
    if extra <= 0:
        return image

    painted = arr.copy()
    new_top = max(0, top - extra)
    if arr.shape[2] == 4:
        painted[new_top:top, left : right + 1] = (0, 0, 0, 255)
    else:
        painted[new_top:top, left : right + 1] = (0, 0, 0)
    return Image.fromarray(painted, mode=image.mode)


def get_basic_text(
    text: str,
    with_date: bool = True,
    font: dict[Any, Any] = FONT,
    width=IMAGE_WIDTH,
    height=IMAGE_HEIGHT,
    split_on_dot=True,
) -> PilImage:

    now = datetime.now()

    (fig, ax) = get_figure(width=width, height=height)

    text = prepare_display_text(text, split_on_dot=split_on_dot)
    max_height_frac = (
        TEXT_MAX_HEIGHT_FRACTION_WITH_DATE if with_date else TEXT_MAX_HEIGHT_FRACTION
    )
    font_size, text = fit_text_block(
        text,
        font,
        width,
        height,
        max_height_frac=max_height_frac,
    )

    ax.text(
        0.5,
        0.5,
        text,
        verticalalignment="center",
        horizontalalignment="center",
        multialignment="center",
        fontsize=font_size,
        linespacing=TEXT_LINE_SPACING,
        **font,
    )

    if with_date:

        subtext = now.strftime(DATE_FORMAT_SHORT)
        subfont_size = calculate_font_size(width, height, subtext, FONT_MONO, target_pct=0.15)

        ax.text(
            1.0,
            0,
            now.strftime(DATE_FORMAT_SHORT),
            verticalalignment="center",
            horizontalalignment="right",
            bbox=BBOX,
            color="white",
            fontsize=subfont_size,
            **FONT_MONO,
        )

    ax.axis("off")

    image = plot_to_image(fig)
    if with_date:
        image = _balance_time_tag(image)

    close(fig)

    return image


def get_basic_404(reason, font=FONT, width=IMAGE_WIDTH, height=IMAGE_HEIGHT):

    (fig, ax) = get_figure(width=width, height=height)

    text_404 = "404"

    now = datetime.now().strftime(DATE_FORMAT_SHORT)

    if reason is None:
        reason = now

    aspect = width / height

    base_size = 200  # Empirically choosen
    font_size = max(8, base_size * np.sqrt(aspect) / np.sqrt(4))

    font_size = calculate_font_size(width, height, text_404, FONT_MONO, target_pct=0.35)

    ax.text(
        0.5,
        0.55,
        text_404,
        verticalalignment="center",
        horizontalalignment="center",
        fontsize=font_size,
        **FONT_MONO,
    )

    reason = ".\n".join([t.strip() for t in reason.split(".")])
    reason = reason.strip()
    reason_font_size = calculate_font_size(width, height, now, FONT_MONO, target_pct=0.15)

    ax.text(
        1.0,
        0,
        reason,
        verticalalignment="bottom",
        horizontalalignment="right",
        bbox=BBOX,
        color="white",
        fontsize=reason_font_size,
        **FONT_MONO,
    )

    ax.axis("off")

    image = plot_to_image(fig)

    close(fig)

    return image


def generate_wifi_qrcode(
    ssid: str,
    password: str,
    wifi_type="WPA",
) -> PilImage:
    wifi_data = f"WIFI:T:{wifi_type};S:{ssid};P:{password};;"

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=8,
        border=4,
    )

    qr.add_data(wifi_data)
    qr.make(fit=True)

    qr_image = qr.make_image(fill_color="black", back_color="white")
    qr_image = qr_image.convert("RGBA")

    return qr_image


def get_basic_wifi(
    wifi_name, wifi_password, wifi_type="WPA", width=IMAGE_WIDTH, height=IMAGE_HEIGHT
) -> PilImage:

    (fig, ax) = get_figure(width=width, height=height)

    qr_image = generate_wifi_qrcode(wifi_name, wifi_password, wifi_type=wifi_type)

    imagebox = OffsetImage(qr_image, zoom=1.0)
    imagebox.image.axes = ax

    ab = AnnotationBbox(imagebox, (0.5, 0.5), xycoords="axes fraction", bboxprops={"lw": 0})

    ax.add_artist(ab)

    ax.axis("off")

    image = plot_to_image(fig)

    close(fig)

    return image
