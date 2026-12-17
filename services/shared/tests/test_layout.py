"""Fitting text into a box. No drawing: these check the numbers."""

import pytest

from shared_constants import IMAGE_DPI
from shared_matplotlib_utils.canvas import FONT
from shared_matplotlib_utils.layout import (
    Box,
    FontMetrics,
    fit_columns,
    fit_poster,
    flow_down,
    wrap_line,
)

BOX = Box(600, 400)
SENTENCE = "the quick brown fox jumps over the lazy dog and keeps running far away"


@pytest.fixture(scope="module")
def metrics():
    return FontMetrics(FONT, linespacing=1.3, dpi=IMAGE_DPI)


def width_of(text: str) -> float:
    return 10.0 * len(text)  # fixed width glyphs, 10 px each


def test_wrap_line_keeps_short_line():
    assert wrap_line("hello world", width_of, 500) == ["hello world"]


def test_wrap_line_rows_fit_and_keep_words():
    rows = wrap_line(SENTENCE, width_of, 200)
    assert len(rows) > 1
    assert " ".join(rows) == SENTENCE
    assert all(width_of(row) <= 200 for row in rows)


def test_wrap_line_keeps_long_word_whole():
    assert wrap_line("a supercalifragilistic b", width_of, 100) != []
    assert any(
        "supercalifragilistic" in row
        for row in wrap_line("a supercalifragilistic b", width_of, 100)
    )


def test_wrap_line_blank():
    assert wrap_line("   ", width_of, 100) == [""]


def test_flow_down_fills_first_column_first():
    assert flow_down(["a", "b", "c", "d", "e"], 2) == [["a", "b", "c"], ["d", "e"]]
    assert flow_down(["a", "b"], 5) == [["a"], ["b"]]
    assert flow_down(["a", "b"], 1) == [["a", "b"]]


def test_metrics_width_scales_with_size(metrics):
    assert metrics.width("hello", 20) == pytest.approx(2 * metrics.width("hello", 10))
    assert metrics.width("", 20) == 0.0


def test_metrics_block_height_grows_with_rows(metrics):
    assert metrics.block_height(0, 20) == 0.0
    assert metrics.block_height(1, 20) < metrics.block_height(2, 20) < metrics.block_height(3, 20)


def test_size_for_width_round_trip(metrics):
    size = metrics.size_for_width("hello", 300)
    assert metrics.width("hello", size) == pytest.approx(300)


@pytest.mark.parametrize("columns", [1, 2, 3])
def test_fit_columns_fits_the_box(metrics, columns):
    lines = [f"line number {i}" for i in range(9)]
    placed = fit_columns(lines, metrics, BOX, columns=columns, max_size=200)
    assert placed.fits
    assert placed.size <= 200
    assert metrics.block_height(max(len(c) for c in placed.rows), placed.size) <= BOX.height


def test_fit_columns_keeps_all_text(metrics):
    lines = [SENTENCE, "", "short"]
    placed = fit_columns(lines, metrics, BOX, columns=1, max_size=200)
    flat = " ".join(row for column in placed.rows for row in column if row)
    assert flat.split() == " ".join(lines).split()


def test_fit_columns_more_text_means_smaller_type(metrics):
    few = fit_columns(["a line"] * 3, metrics, BOX, columns=1, max_size=500)
    many = fit_columns(["a line"] * 20, metrics, BOX, columns=1, max_size=500)
    assert many.size < few.size


def test_fit_poster_short_text_keeps_breaks(metrics):
    placed = fit_poster(["Hello", "world"], metrics, BOX, grow_up_to=20)
    assert placed.rows == [["Hello", "world"]]
    assert placed.fits


def test_fit_poster_wraps_long_line_to_grow(metrics):
    plain = fit_poster([SENTENCE], metrics, BOX, grow_up_to=0)
    grown = fit_poster([SENTENCE], metrics, BOX, grow_up_to=60)
    assert len(grown.rows[0]) > 1
    assert grown.size > plain.size


def test_auto_columns_stay_single_for_few_lines(metrics):
    placed = fit_columns(["one", "two"], metrics, BOX, columns="auto", max_size=60)
    assert placed.columns == 1


def test_auto_columns_split_a_long_list(metrics):
    placed = fit_columns(["a line"] * 30, metrics, BOX, columns="auto", max_size=60)
    assert placed.columns > 1


def test_columns_count_is_clamped(metrics):
    placed = fit_columns(["a line"] * 30, metrics, BOX, columns=9, max_size=60)
    assert placed.columns <= 3
