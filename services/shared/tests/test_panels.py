"""The pictures.

Every picture is also written as a PNG under pytest's tmp_path. To look at
them: pytest --basetemp=out  (then open out/<test name>/*.png).
"""

import pytest

from shared_constants import IMAGE_HEIGHT, IMAGE_WIDTH
from shared_matplotlib_utils import get_basic_404, get_basic_text, get_basic_wifi
from shared_matplotlib_utils.panels import split_sentences, text_lines

LONG = "Remember to water the plants, feed the cat, and take out the recycling before leaving"
LIST = "\n".join(f"item {i}" for i in range(14))

TEXTS = {
    "short": "Hello",
    "sentences": "One. Two. Three.",
    "long": LONG,
    "list": LIST,
    "blank_gaps": "first\n\n\n\nsecond",
}


def test_text_lines_collapses_blank_runs():
    assert text_lines("a\n\n\n\nb", max_blank_run=1) == ["a", "", "b"]
    assert text_lines("a\n\n\n\nb", max_blank_run=2) == ["a", "", "", "b"]
    assert text_lines("\n\n  \n") == []
    assert text_lines("\r\nfoo\r\n") == ["foo"]


def test_split_sentences():
    assert split_sentences("One. Two. Three.") == "One.\nTwo.\nThree."
    assert split_sentences("a\n\nb. c") == "a\n\nb.\nc"


@pytest.mark.parametrize("name", TEXTS)
@pytest.mark.parametrize("with_date", [True, False])
def test_poster(name, with_date, tmp_path):
    image = get_basic_text(TEXTS[name], with_date=with_date)
    assert image.size == (IMAGE_WIDTH, IMAGE_HEIGHT)
    image.save(tmp_path / f"poster_{name}_{'date' if with_date else 'nodate'}.png")


@pytest.mark.parametrize("name", ["list", "long"])
@pytest.mark.parametrize("columns", [None, 1, 2, 3])
def test_columns(name, columns, tmp_path):
    image = get_basic_text(TEXTS[name], columns=columns or "auto")
    assert image.size == (IMAGE_WIDTH, IMAGE_HEIGHT)
    image.save(tmp_path / f"columns_{name}_{columns or 'auto'}.png")


def test_empty_text_draws_blank_panel(tmp_path):
    image = get_basic_text("", with_date=False)
    assert image.size == (IMAGE_WIDTH, IMAGE_HEIGHT)
    assert image.convert("L").getextrema() == (255, 255)
    image.save(tmp_path / "empty.png")


def test_text_is_inside_the_panel():
    """Poster ink never touches the edges."""

    image = get_basic_text(LIST, with_date=False).convert("L")
    box = image.point(lambda v: 255 if v < 128 else 0).getbbox()
    assert box is not None
    left, top, right, bottom = box
    assert left > 0 and top > 0 and right < image.width and bottom < image.height


def test_custom_size(tmp_path):
    image = get_basic_text("Small panel", width=300, height=200)
    assert image.size == (300, 200)
    image.save(tmp_path / "small.png")


def test_404(tmp_path):
    for name, reason in {"now": None, "reason": "Not found. Try later."}.items():
        image = get_basic_404(reason)
        assert image.size == (IMAGE_WIDTH, IMAGE_HEIGHT)
        image.save(tmp_path / f"404_{name}.png")


def test_wifi(tmp_path):
    image = get_basic_wifi("my-net", "secret")
    assert image.size == (IMAGE_WIDTH, IMAGE_HEIGHT)
    image.save(tmp_path / "wifi.png")
