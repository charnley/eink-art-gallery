"""The pictures this package actually draws: text, a 404, and a wifi code."""

from datetime import datetime

import qrcode
from matplotlib.figure import Figure
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from PIL.Image import Image as PilImage
from shared_constants import DATE_FORMAT_SHORT, IMAGE_DPI, IMAGE_HEIGHT, IMAGE_WIDTH

from .badge import balance_date, draw_date
from .canvas import BBOX, FONT, FONT_MONO, figure_image, new_figure
from .layout import MAX_COLUMNS, FontMetrics, choose_columns, place_text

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

    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not text.strip():
        return []

    lines: list[str] = []
    blank_run = 0
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            blank_run += 1
            if blank_run <= max_blank_run:
                lines.append("")
            continue
        blank_run = 0
        lines.append(stripped)

    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def split_sentences(text: str) -> str:
    """Put each sentence on its own line and keep a blank line the author wrote."""

    lines: list[str] = []
    for line in text_lines(text, max_blank_run=2):
        if not line:
            lines.append("")
            continue
        trailing_dot = line.endswith(".")
        pieces = line.split(".")
        if trailing_dot:
            pieces = pieces[:-1]
        for index, piece in enumerate(pieces):
            piece = piece.strip()
            if not piece:
                continue
            if index < len(pieces) - 1 or trailing_dot:
                lines.append(f"{piece}.")
            else:
                lines.append(piece)
    return "\n".join(lines).strip("\n")


def _finish(fig: Figure, with_date: bool) -> PilImage:
    """Rasterize the figure. With a date, even the time-tag padding."""

    image = figure_image(fig)
    if with_date:
        image = balance_date(image)
    return image


def _draw_block(fig: Figure, rows: list[str], size: float, font: dict, linespacing: float) -> None:
    """Draw the poster lines, centered on the figure."""

    fig.text(
        0.5,
        0.5,
        "\n".join(rows),
        ha="center",
        va="center",
        multialignment="center",
        fontsize=size,
        linespacing=linespacing,
        **font,
    )


def _poster(text: str, font: dict, width: int, height: int, with_date: bool, split_on_dot: bool) -> PilImage:
    """Centered poster. split_on_dot puts each sentence on its own line."""

    source = split_sentences(text) if split_on_dot else text
    lines = text_lines(source, max_blank_run=2)
    fig, ax = new_figure(width=width, height=height)
    ax.axis("off")
    if lines:
        metrics = FontMetrics(font, POSTER_LEADING, IMAGE_DPI)
        height_frac = POSTER_HEIGHT_WITH_DATE if with_date else POSTER_HEIGHT
        placed = place_text(
            lines,
            metrics,
            POSTER_WIDTH * width,
            height_frac * height,
            max_size=10_000,
            grow_up_to=COMFORTABLE_SIZE * height,
        )
        _draw_block(fig, placed.rows[0], placed.size, font, POSTER_LEADING)
    if with_date:
        draw_date(ax, datetime.now(), width, IMAGE_DPI)
    return _finish(fig, with_date)


def _column_top(block_height: float, canvas_height: float, band: tuple[float, float]) -> float:
    """Figure-fraction y for the top of the column stack.

    The stack is centered, then moved up so it stays inside the band. The
    lower edge of the band keeps the text clear of the date.
    """

    center = canvas_height / 2
    bottom = center - block_height / 2
    top = center + block_height / 2
    low, high = band[0] * canvas_height, band[1] * canvas_height
    if bottom < low:
        top += low - bottom
    if top > high:
        top = high
    return top / canvas_height


def _columns(
    text: str,
    font: dict,
    width: int,
    height: int,
    with_date: bool,
    columns: int | None,
) -> PilImage:
    """Left-aligned lines, drawn as written.

    columns None tries one, two, and three columns and keeps an extra column
    only when the type grows enough. A given count is clamped to 1..MAX_COLUMNS.
    """

    lines = text_lines(text, max_blank_run=1)
    fig, ax = new_figure(width=width, height=height)
    ax.axis("off")
    if lines:
        metrics = FontMetrics(font, COLUMN_LEADING, IMAGE_DPI)
        band = BAND_WITH_DATE if with_date else BAND
        box_width = COLUMN_WIDTH * width
        box_height = (band[1] - band[0]) * height
        max_size = metrics.size_for_line(height, COLUMN_MAX_LINE)
        if columns is None:
            limit = max(1, min(MAX_COLUMNS, sum(1 for line in lines if line)))
            options = [
                place_text(lines, metrics, box_width, box_height, columns=count, max_size=max_size)
                for count in range(1, limit + 1)
            ]
            placed = choose_columns(options)
        else:
            count = max(1, min(int(columns), MAX_COLUMNS))
            placed = place_text(lines, metrics, box_width, box_height, columns=count, max_size=max_size)

        tallest = max(len(rows) for rows in placed.rows)
        top = _column_top(metrics.block_height(tallest, placed.size), height, band)
        span = len(placed.rows)
        column_width = (box_width - placed.gutter * (span - 1)) / span
        pitch = column_width + placed.gutter
        for index, rows in enumerate(placed.rows):
            fig.text(
                COLUMN_LEFT + index * pitch / width,
                top,
                "\n".join(rows),
                ha="left",
                va="top",
                fontsize=placed.size,
                linespacing=COLUMN_LEADING,
                clip_on=False,
                **font,
            )
    if with_date:
        draw_date(ax, datetime.now(), width, IMAGE_DPI)
    return _finish(fig, with_date)


def get_basic_text(
    text: str,
    with_date: bool = True,
    font: dict | None = None,
    width: int = IMAGE_WIDTH,
    height: int = IMAGE_HEIGHT,
    split_on_dot: bool = True,
    columns: int | None = None,
    use_auto_column: bool = False,
) -> PilImage:
    """Centered text, or left-aligned lines when columns are requested.

    Centered text puts each sentence on its own line unless split_on_dot is
    false. Column text is drawn as written: newlines are the lines and a
    blank line is a gap. use_auto_column picks one to three columns. An
    explicit columns value wins.
    """

    chosen = FONT if font is None else font
    if use_auto_column or columns is not None:
        forced = None if use_auto_column and columns is None else columns
        return _columns(text, chosen, width, height, with_date, forced)
    return _poster(text, chosen, width, height, with_date, split_on_dot)


def get_basic_404(reason, width: int = IMAGE_WIDTH, height: int = IMAGE_HEIGHT) -> PilImage:
    """A large mono 404, with reason in the corner badge.

    reason None is the current time. Any other reason is split into one
    line per sentence. The badge keeps the font em-box padding.
    """

    fig, ax = new_figure(width=width, height=height)
    ax.axis("off")
    label = "404"
    metrics = FontMetrics(FONT_MONO, linespacing=1.0, dpi=IMAGE_DPI)
    ax.text(
        0.5,
        0.55,
        label,
        va="center",
        ha="center",
        fontsize=metrics.size_for_width(label, 0.35 * width),
        **FONT_MONO,
    )

    if reason is None:
        reason = datetime.now().strftime(DATE_FORMAT_SHORT)
    reason = ".\n".join(part.strip() for part in str(reason).split(".")).strip()
    stamp = datetime.now().strftime(DATE_FORMAT_SHORT)
    ax.text(
        1.0,
        0,
        reason,
        va="bottom",
        ha="right",
        bbox=BBOX,
        color="white",
        fontsize=metrics.size_for_width(stamp, 0.15 * width),
        **FONT_MONO,
    )
    return figure_image(fig)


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
    imagebox = OffsetImage(qr_image, zoom=1.0)
    imagebox.image.axes = ax
    ax.add_artist(AnnotationBbox(imagebox, (0.5, 0.5), xycoords="axes fraction", bboxprops={"lw": 0}))
    ax.axis("off")
    return figure_image(fig)
