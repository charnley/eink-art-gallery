"""Fit lines of text into a box.

Everything here comes down to fit(): the largest type size at which the lines
(optionally wrapped, optionally in columns) fit in a box. fit_poster and
fit_columns are the two ways the panels call it.
"""

from dataclasses import dataclass
from typing import Any, Callable, Literal

from matplotlib.font_manager import FontProperties

from .canvas import new_figure

MIN_SIZE = 8.0
# A wrapped row shorter than this, compared with its siblings, is a leftover word.
EVEN_ROW_RATIO = 0.58
# Another column has to buy this much more type, or the split is not worth it.
COLUMN_GAIN = 1.22
COLUMN_GAP_EM = 2.4
MAX_COLUMNS = 3
# A poster block under this share of the box height is "sparse" and may wrap to grow.
SPARSE_BLOCK_RATIO = 0.5
# Rows may overshoot their column by this many pixels before they stop fitting.
WIDTH_SLACK_PX = 1
# Bisection steps when searching for the largest fitting size.
SEARCH_STEPS = 16


class FontMetrics:
    """Widths and line heights for one font.

    Everything is measured once at a reference size and scaled, because text
    width and height are linear in the font size.
    """

    ref = 48.0

    def __init__(self, font: dict[str, Any], linespacing: float, dpi: float):
        fig, ax = new_figure(width=int(4 * dpi), height=int(4 * dpi), dpi=dpi)
        fig.canvas.draw()
        self._renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
        self._props = FontProperties(
            family=font.get("fontfamily"), weight=font.get("fontweight"), size=self.ref
        )
        self._widths: dict[str, float] = {}

        # One line and two lines of a probe text give the height and the line advance.
        probe = ax.text(0.5, 0.5, "Ag", fontsize=self.ref, linespacing=linespacing, **font)
        self._one_line = self._probe_height(fig, probe)
        probe.set_text("Ag\nAg")
        two_lines = self._probe_height(fig, probe)
        self._advance = max(two_lines - self._one_line, self._one_line)

    def _probe_height(self, fig, probe) -> float:
        fig.canvas.draw()
        return probe.get_window_extent(renderer=self._renderer).height

    def width(self, text: str, size: float) -> float:
        """Width of text at size, in pixels."""

        if not text:
            return 0.0
        if text not in self._widths:
            width, _height, _descent = self._renderer.get_text_width_height_descent(
                text, self._props, False
            )
            self._widths[text] = width
        return self._widths[text] * size / self.ref

    def block_height(self, rows: int, size: float) -> float:
        """Height of a stack of rows at size, in pixels."""

        if rows <= 0:
            return 0.0
        return (self._one_line + (rows - 1) * self._advance) * size / self.ref

    def size_for_width(self, text: str, target: float) -> float:
        """Point size that draws text target pixels wide."""

        width = self.width(text, self.ref)
        return self.ref * target / width if width > 0 else self.ref

    def size_for_line(self, canvas_height: float, fraction: float) -> float:
        """Point size whose single line is fraction of canvas_height."""

        return max(MIN_SIZE, self.ref * fraction * canvas_height / self._one_line)


_METRICS: dict[str, FontMetrics] = {}


def get_metrics(font: dict[str, Any], linespacing: float, dpi: float) -> FontMetrics:
    """A FontMetrics for the font, built once and then reused.

    Measuring needs a figure and a few draws, so a fresh FontMetrics per
    picture is the slowest part of drawing text.
    """

    key = repr((sorted(font.items()), linespacing, dpi))
    if key not in _METRICS:
        _METRICS[key] = FontMetrics(font, linespacing, dpi)
    return _METRICS[key]


@dataclass(frozen=True)
class Box:
    """The pixel area the text has to fit in."""

    width: float
    height: float


@dataclass(frozen=True)
class Placement:
    """One fit. rows holds the wrapped text of each column, filled top to bottom.

    size is the point size and gutter the gap between columns in pixels. fits
    is false when a row is wider than its column or a column is taller than
    the box.
    """

    size: float
    rows: list[list[str]]
    gutter: float
    fits: bool

    @property
    def columns(self) -> int:
        return len(self.rows)


def wrap_line(line: str, width_of: Callable[[str], float], max_width: float) -> list[str]:
    """Break a line on spaces into rows of similar width, none wider than max_width.

    Rows are chosen to minimise the squared leftover space, so no row is a
    lonely word. A word wider than max_width is kept whole; that row then
    fails the fit and the caller tries a smaller size.
    """

    words = line.split()
    if len(words) <= 1 or width_of(line) <= max_width:
        return [line.strip()]

    count = len(words)
    cost = [0.0] * (count + 1)  # cost[i]: best total cost of wrapping words[i:]
    next_start = [count] * (count + 1)  # where the row that starts at i ends
    for start in range(count - 1, -1, -1):
        cost[start] = float("inf")
        for end in range(start + 1, count + 1):
            width = width_of(" ".join(words[start:end]))
            if width > max_width and end > start + 1:
                break
            slack = max_width - width
            row_cost = slack**2 if slack >= 0 else 100 * slack**2
            if row_cost + cost[end] < cost[start]:
                cost[start] = row_cost + cost[end]
                next_start[start] = end

    rows: list[str] = []
    start = 0
    while start < count:
        end = next_start[start]
        rows.append(" ".join(words[start:end]))
        start = end
    return rows


def _is_even(rows: list[str], width_of: Callable[[str], float]) -> bool:
    """True when every wrapped row is at least EVEN_ROW_RATIO of the longest."""

    widths = [width_of(row) for row in rows]
    return min(widths) >= EVEN_ROW_RATIO * max(widths)


def flow_down(lines: list[str], columns: int) -> list[list[str]]:
    """Fill the first column from top to bottom, then the next."""

    per_column = max(1, -(-len(lines) // columns))  # ceiling division
    return [lines[i : i + per_column] for i in range(0, len(lines), per_column)] or [[]]


def fit(
    lines: list[str],
    metrics: FontMetrics,
    box: Box,
    *,
    max_size: float,
    columns: int = 1,
    wrap: bool = True,
    even: bool = False,
) -> Placement:
    """The largest size up to max_size at which the lines fit in the box.

    wrap lets long lines wrap to the column width; without it the lines stay
    as given. even also rejects a wrap that leaves a short leftover row.
    Found by bisection, since a size that fits implies every smaller one does.
    """

    def at(size: float) -> Placement:
        def width_of(text: str) -> float:
            return metrics.width(text, size)

        gutter = COLUMN_GAP_EM * width_of("n") if columns > 1 else 0.0
        column_width = (box.width - gutter * (columns - 1)) / columns
        fits = column_width > 0
        rows_per_column = []
        for chunk in flow_down(lines, columns):
            rows: list[str] = []
            for line in chunk:
                parts = wrap_line(line, width_of, column_width) if wrap and line else [line]
                if line and even and not _is_even(parts, width_of):
                    fits = False
                if any(width_of(part) > column_width + WIDTH_SLACK_PX for part in parts):
                    fits = False
                rows.extend(parts)
            rows_per_column.append(rows)
        tallest = max(len(rows) for rows in rows_per_column)
        if metrics.block_height(tallest, size) > box.height:
            fits = False
        return Placement(size, rows_per_column, gutter, fits)

    best = at(MIN_SIZE)
    low, high = MIN_SIZE, max(MIN_SIZE, max_size)
    for _ in range(SEARCH_STEPS):
        mid = (low + high) / 2
        found = at(mid)
        if found.fits:
            best, low = found, mid
        else:
            high = mid
    return best


def fit_poster(
    lines: list[str], metrics: FontMetrics, box: Box, *, grow_up_to: float
) -> Placement:
    """Fit centered lines in one column, keeping the author's line breaks.

    A long line wraps only when the unwrapped size is still below grow_up_to
    and the block uses under SPARSE_BLOCK_RATIO of the box height. Otherwise
    the unwrapped fit is returned.
    """

    plain = fit(lines, metrics, box, max_size=box.height, wrap=False)
    block_height = metrics.block_height(len(lines), plain.size)
    if plain.size >= grow_up_to or block_height >= SPARSE_BLOCK_RATIO * box.height:
        return plain
    grown = fit(lines, metrics, box, max_size=grow_up_to, even=True)
    return grown if grown.fits and grown.size >= plain.size else plain


def fit_columns(
    lines: list[str],
    metrics: FontMetrics,
    box: Box,
    *,
    columns: int | Literal["auto"],
    max_size: float,
) -> Placement:
    """Fit left-aligned lines into columns, wrapping long lines.

    columns is a count (at most MAX_COLUMNS) or "auto". Auto starts with one
    column and moves to the next only when the type grows by COLUMN_GAIN.
    """

    if columns != "auto":
        count = max(1, min(int(columns), MAX_COLUMNS))
        return fit(lines, metrics, box, max_size=max_size, columns=count)

    limit = max(1, min(MAX_COLUMNS, sum(1 for line in lines if line)))
    options = [fit(lines, metrics, box, max_size=max_size, columns=n) for n in range(1, limit + 1)]
    fitting = [option for option in options if option.fits] or options
    chosen = fitting[0]
    for option in fitting[1:]:
        if option.size >= COLUMN_GAIN * chosen.size:
            chosen = option
    return chosen
