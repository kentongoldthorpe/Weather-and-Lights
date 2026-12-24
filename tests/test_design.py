"""The rules in docs/design-guide.md that can be checked without a browser."""

import re
from io import BytesIO
from pathlib import Path

import pytest
from pptx import Presentation

from weather_light.adapters.slides import SMALLEST
from weather_light.adapters.web import FOLDER

BOISE = {
    "lat": 43.6135,
    "lon": -116.2035,
    "time_zone": "America/Boise",
    "start": "2026-12-22",
}
STYLE = (FOLDER / "static/style.css").read_text()
LIGHT, DARK = (
    dict(re.findall(r"--([\w-]+): (#\w+);", block))
    for block in STYLE.split("@media screen")[:2]
)


def luminance(color):
    digits = color.lstrip("#")
    if len(digits) == 3:
        digits = "".join(2 * digit for digit in digits)
    parts = [int(digits[n : n + 2], 16) / 255 for n in (0, 2, 4)]
    linear = [((p + 0.055) / 1.055) ** 2.4 if p > 0.04 else p / 12.92 for p in parts]
    return sum(a * b for a, b in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


def contrast(one, other):
    low, high = sorted((luminance(one), luminance(other)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("colors", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize(
    ("text", "behind"),
    [
        ("ink", "page"),
        ("ink", "panel"),
        ("ink", "field"),
        ("ink", "problem"),
        ("soft-ink", "page"),
        ("soft-ink", "panel"),
        ("example-ink", "field"),
        ("accent", "page"),
        ("accent", "field"),
        ("accent-ink", "accent"),
    ],
)
def test_text_is_clear(colors, text, behind):
    assert contrast(colors[text], colors[behind]) >= 4.5


def test_letters_on_ratings_are_clear():
    found = re.findall(
        r"^\.(?:green|amber|red) \{ background: (#\w+); color: (#\w+)", STYLE, re.M
    )
    assert len(found) == 3
    assert all(contrast(*pair) >= 4.5 for pair in found)


def test_controls_are_large_enough_to_touch():
    rule = re.search(r"form :is\(\.fields input, select, button\) \{(.*?)\}", STYLE)
    assert rule is not None and "height: 48px" in rule[1]
    for name in ("fields", "buttons"):
        gap = re.search(rf"^\.{name} \{{.*?gap: (\d+)px", STYLE, re.M)
        assert gap is not None and int(gap[1]) >= 8


def test_row_names_stay_in_view(client):
    rule = re.search(r"tr > th:first-child \{ (position: sticky; left: -1px;)", STYLE)
    assert rule is not None
    page = client.get("/", params=BOISE).text
    table = re.search(r'<section class="chart weather">.*?</table>', page, re.DOTALL)
    assert table is not None
    for row in re.findall(r"<tr>(.*?)</tr>", table[0], re.DOTALL):
        assert row.lstrip().startswith("<th")


def test_no_text_is_tiny_on_the_page():
    sizes = re.findall(r"font(?:-size)?: (\d+)px", STYLE)
    assert sizes and min(map(int, sizes)) >= 11


@pytest.mark.parametrize("days", [1, 5, 7])
def test_no_text_is_tiny_on_slides(client, days):
    deck = Presentation(
        BytesIO(client.get("/slides", params={**BOISE, "days": days}).content)
    )
    frames = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                frames.append(shape.text_frame)
            elif shape.has_table:
                frames += [cell.text_frame for cell in shape.table.iter_cells()]
    runs = [run for f in frames for p in f.paragraphs for run in p.runs]
    assert runs
    assert all(run.font.size.pt >= SMALLEST for run in runs if run.text.strip())


def test_site_icon_exists(client):
    address = re.search(r'rel="icon"[^>]*href="([^"]+)"', client.get("/").text)
    assert address is not None and client.get(address[1]).status_code == 200


def test_guide_gives_the_same_slide_limit():
    guide = Path(__file__).parent.parent / "docs/design-guide.md"
    assert f"{SMALLEST} pt" in guide.read_text()
