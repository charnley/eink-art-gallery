"""Fit lines of text into a box.

A poster and a column list share one measurement. A poster wraps a long line
only when the panel would otherwise sit empty. A column list takes the largest
type that fits, and an extra column is kept only when that type grows clearly.
"""

from dataclasses import dataclass
from typing import Callable

from matplotlib.font_manager import FontProperties

from .canvas import new_figure

MIN_SIZE = 8.0
# A wrapped row shorter than this, compared with its siblings, is a leftover word.
EVEN_ROW_RATIO = 0.58
# Another column has to buy this much more type, or the split is not worth it.
COLUMN_GAIN = 1.22
COLUMN_GAP_EM = 2.4
MAX_COLUMNS = 3


class FontMetrics:
    """Widths and line spacing for one font. Measured once at a reference size, then scaled."""

    def __init__(self, font: dict, linespacing: float, dpi: int):
        self.font = font
        self.linespacing = linespacing
        self.ref = 48.0
        fig, ax = new_figure(width=int(4 * dpi), height=int(4 * dpi), dpi=dpi)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        props = FontProperties(
            family=font.get("fontfamily"),
            weight=font.get("fontweight"),
            size=self.ref,
        )
        probe = ax.text(
            0.5,
            0.5,
            "Ag",
            ha="center",
            va="center",
            fontsize=self.ref,
            linespacing=linespacing,
            **font,
        )
        fig.canvas.draw()
        one = probe.get_window_extent(renderer=renderer).height
        probe.set_text("Ag\nAg")
        fig.canvas.draw()
        two = probe.get_window_extent(renderer=renderer).height

        self._renderer = renderer
        self._props = props
        self._fig = fig
        self._width_at_ref: dict[str, float] = {}
        self._one_line = one
        self._advance = max(two - one, one)

    def width(self, text: str, size: float) -> float:
        """Width of text at size, in pixels. Empty text is zero."""

        if not text:
            return 0.0
        cached = self._width_at_ref.get(text)
        if cached is None:
            cached, _height, _descent = self._renderer.get_text_width_height_descent(
                text, self._props, False
            )
            self._width_at_ref[text] = cached
        return cached * (size / self.ref)

    def block_height(self, rows: int, size: float) -> float:
        """Height of a stack of rows at size, in pixels, using this leading."""

        if rows <= 0:
            return 0.0
        scale = size / self.ref
        if rows == 1:
            return self._one_line * scale
        return (self._one_line + (rows - 1) * self._advance) * scale

    def size_for_width(self, text: str, target: float) -> float:
        """Point size that draws text target pixels wide."""

        width = self.width(text, self.ref)
        if width <= 0:
            return self.ref
        return self.ref * target / width

    def size_for_line(self, canvas_height: float, fraction: float) -> float:
        """Point size whose single line is fraction of canvas_height."""

        if self._one_line <= 0:
            return MIN_SIZE
        return max(MIN_SIZE, self.ref * (fraction * canvas_height) / self._one_line)


@dataclass(frozen=True)
class Placement:
    """One measured fit of the lines into the box.

    size is the point size. rows is the wrapped text of each column, filled
    top to bottom. gutter is the gap between columns, in pixels. extra_wraps
    counts rows that wrapping added. hit_cap means this size is already at
    the allowed maximum. fits is false when a row is wider than its column
    or the stack is taller than the box.
    """

    columns: int
    size: float
    rows: list[list[str]]
    gutter: float
    extra_wraps: int
    hit_cap: bool
    fits: bool


def wrap_line(line: str, width_of: Callable[[str], float], max_width: float) -> list[str]:
    """Break a line on spaces so the rows stay near max_width.

    A word wider than the measure is kept whole. That row then fails the fit,
    and the search tries a smaller size instead of slicing the word.
    """

    if not line.strip():
        return [""]
    words = line.split()
    if len(words) <= 1 or width_of(line) <= max_width:
        return [line]

    spans: dict[tuple[int, int], float] = {}

    def span(start: int, end: int) -> float:
        key = (start, end)
        cached = spans.get(key)
        if cached is None:
            cached = width_of(" ".join(words[start:end]))
            spans[key] = cached
        return cached

    count = len(words)
    cost = [float("inf")] * (count + 1)
    breaks = list(range(1, count + 1)) + [count]
    cost[count] = 0.0
    for start in range(count - 1, -1, -1):
        for end in range(start + 1, count + 1):
            width = span(start, end)
            if width > max_width and end > start + 1:
                break
            slack = max_width - width
            penalty = slack * slack if slack >= 0 else (width - max_width) ** 2 * 100
            total = penalty + cost[end]
            if total < cost[start]:
                cost[start] = total
                breaks[start] = end

    rows: list[str] = []
    index = 0
    while index < count:
        end = max(breaks[index], index + 1)
        rows.append(" ".join(words[index:end]))
        index = end
    return rows


def _even(rows: list[str], width_of: Callable[[str], float]) -> bool:
    """True when every wrapped row is at least EVEN_ROW_RATIO of the longest."""

    filled = [row for row in rows if row.strip()]
    if len(filled) < 2:
        return True
    widths = [width_of(row) for row in filled]
    return min(widths) >= EVEN_ROW_RATIO * max(widths)


def flow_down(lines: list[str], columns: int) -> list[list[str]]:
    """Fill the first column from top to bottom, then the next."""

    columns = max(1, min(columns, len(lines)))
    if columns == 1:
        return [list(lines)]
    per_column = (len(lines) + columns - 1) // columns
    chunks: list[list[str]] = []
    for index in range(columns):
        chunk = lines[index * per_column : (index + 1) * per_column]
        if chunk:
            chunks.append(chunk)
    return chunks


def _layout_at(
    lines: list[str],
    metrics: FontMetrics,
    box_width: float,
    box_height: float,
    size: float,
    columns: int,
    max_size: float,
    wrap: bool,
    even: bool,
) -> Placement:
    """Try one point size.

    fits is false when a row is wider than its column, an even wrap leaves a
    short leftover, or the tallest column is taller than the box. A word
    wider than the column fails this size and stays whole.
    """

    def width_of(text: str) -> float:
        return metrics.width(text, size)

    gutter = COLUMN_GAP_EM * width_of("n") if columns > 1 else 0.0
    column_width = (box_width - gutter * (columns - 1)) / max(columns, 1)
    wrapped: list[list[str]] = []
    extra = 0
    fits = column_width > 0
    for chunk in flow_down(lines, columns):
        rows: list[str] = []
        for line in chunk:
            if not line.strip():
                rows.append("")
                continue
            parts = wrap_line(line, width_of, column_width) if wrap else [line]
            if even and not _even(parts, width_of):
                fits = False
            if any(part and width_of(part) > column_width + 1 for part in parts):
                fits = False
            extra += max(0, len(parts) - 1)
            rows.extend(parts)
        wrapped.append(rows)

    tallest = max((len(rows) for rows in wrapped), default=0)
    if metrics.block_height(tallest, size) > box_height:
        fits = False
    return Placement(
        columns=len(wrapped),
        size=size,
        rows=wrapped,
        gutter=gutter,
        extra_wraps=extra,
        hit_cap=fits and size >= max_size * 0.97,
        fits=fits,
    )


def _largest(
    lines: list[str],
    metrics: FontMetrics,
    box_width: float,
    box_height: float,
    columns: int,
    max_size: float,
    wrap: bool,
    even: bool,
) -> Placement:
    """The largest size at or below max_size that fits.

    With wrapping off, that size is the smaller of the width limit and the
    height limit. With wrapping on, it is a binary search up from MIN_SIZE.
    """

    if not wrap:
        content = [line for line in lines if line.strip()]
        longest = max((metrics.width(line, metrics.ref) for line in content), default=0.0)
        stack = metrics.block_height(len(lines), metrics.ref)
        if longest <= 0 or stack <= 0:
            return Placement(1, MIN_SIZE, [list(lines)], 0.0, 0, False, True)
        size = min(max_size, metrics.ref * box_width / longest, metrics.ref * box_height / stack)
        return _layout_at(
            lines,
            metrics,
            box_width,
            box_height,
            max(MIN_SIZE, size),
            columns,
            max_size,
            False,
            False,
        )

    high = max(MIN_SIZE, max_size)
    best = _layout_at(lines, metrics, box_width, box_height, MIN_SIZE, columns, max_size, True, even)
    low = MIN_SIZE
    for _ in range(16):
        mid = (low + high) / 2
        found = _layout_at(lines, metrics, box_width, box_height, mid, columns, max_size, True, even)
        if found.fits:
            best = found
            low = mid
        else:
            high = mid
    return best


def place_text(
    lines: list[str],
    metrics: FontMetrics,
    box_width: float,
    box_height: float,
    *,
    columns: int = 1,
    max_size: float,
    even: bool = False,
    grow_up_to: float | None = None,
) -> Placement:
    """Fit lines into the box.

    columns applies when grow_up_to is omitted: every line may wrap, and the
    largest fitting size is kept.

    grow_up_to is the poster case. The author's line breaks stay, and a long
    line wraps only when the unwrapped size is still below grow_up_to and the
    block uses less than half the box. That wrap is a single column.
    """

    if grow_up_to is None:
        return _largest(
            lines, metrics, box_width, box_height, columns, max_size, wrap=True, even=even
        )

    plain = _largest(
        lines, metrics, box_width, box_height, 1, max_size, wrap=False, even=False
    )
    block_height = metrics.block_height(len(lines), plain.size)
    if plain.size >= grow_up_to or block_height >= 0.5 * box_height:
        return plain
    grown = _largest(
        lines, metrics, box_width, box_height, 1, grow_up_to, wrap=True, even=True
    )
    if grown.fits and grown.size >= plain.size:
        return grown
    return plain


def choose_columns(options: list[Placement]) -> Placement:
    """Pick the fewest columns, then take more only when the type grows enough.

    The next option is kept when its size is at least COLUMN_GAIN times
    larger and it adds at most two wraps. The search stops once the current
    choice is already at the line-size cap. Pass options in increasing
    column count.
    """

    usable = [option for option in options if option.fits] or options
    chosen = min(usable, key=lambda option: option.columns)
    for option in usable:
        if option.columns <= chosen.columns or chosen.hit_cap:
            continue
        gain = option.size / chosen.size if chosen.size else 1
        if gain >= COLUMN_GAIN and option.extra_wraps <= chosen.extra_wraps + 2:
            chosen = option
    return chosen
