"""The charts as PowerPoint tables and shapes, which can be edited there."""

from dataclasses import replace
from io import BytesIO
from pathlib import Path
from textwrap import wrap
from typing import Any

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_PATTERN
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Inches, Pt

from weather_light.adapters import method
from weather_light.adapters.chart_data import (
    BAR_HEIGHT,
    BAR_TOP,
    DRAWING_WIDTH,
    LETTERS,
    LEVEL_KEY,
    LIGHT_KEY,
    MOON_RADIUS,
    MOON_X,
    MOON_Y,
    ROW_HEIGHT,
    Cell,
    Heading,
    LightChart,
    NightRow,
    Row,
    WeatherChart,
)
from weather_light.core.effects import Level
from weather_light.core.timeline import Light

WIDE, HIGH, EDGE = 13.333, 7.5, 0.4  # inches
BLACK, WHITE, SHADE = RGBColor(0x0B, 0x0B, 0x0B), RGBColor(255, 255, 255), "F3F3F3"
# Each differs in lightness too, for gray printers and color-blind readers.
LEVEL_FILLS = {Level.GREEN: "9BE39A", Level.AMBER: "E89600", Level.RED: "A81C28"}
LIGHT_FILLS = {
    Light.DAY: "FFE45C",
    Light.TWILIGHT: "75609A",
    Light.MOONLIGHT: "8FBDE0",
    Light.NIGHT: "141414",
}
ALIGN = {"start": PP_ALIGN.LEFT, "middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}
ARROWS = "↓↙←↖↑↗→↘"  # the way the wind blows, for wind from N, NE, E and so on
GRID_STYLE = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # "No Style, Table Grid"
# A thin white edge behind letters. PowerPoint draws the glow, and Keynote the shadow.
# An outline would cover part of the letters.
EDGED = (
    f"<a:effectLst {nsdecls('a')}>"
    '<a:glow rad="19050"><a:srgbClr val="FFFFFF"/></a:glow>'
    '<a:outerShdw blurRad="25400" dist="0" algn="ctr" rotWithShape="0">'
    '<a:srgbClr val="FFFFFF"/></a:outerShdw></a:effectLst>'
)
NAME_WIDTH = 1.25
TABLE_TOP, HEADER_HEIGHT = 0.82, 0.26
PICTURE_HEIGHT = 0.45
PICTURE_ROOM = 0.54
NOTES_HEIGHT = 0.9
TABLE_SPACE = HIGH - TABLE_TOP - NOTES_HEIGHT - 0.45
SMALLEST, LARGEST = 8, 12  # points, for text on any slide and in the tables
NAME_SIZE = 10
LINE = 1.3  # height of a line of text, for its size
PICTURES = Path(__file__).parent.parent / "web" / "pictures"  # from scripts/


def make_slides(light: LightChart, weather: WeatherChart | None) -> bytes:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(WIDE), Inches(HIGH)
    if weather is not None:
        _weather_slide(_add_slide(deck, weather.heading), weather)
        _effects_slide(_add_slide(deck, weather.heading, "Effects: "), weather)
    _light_slide(_add_slide(deck, light.heading), light)
    if weather is not None:  # the method is for the crossover in that chart
        _method_slide(_titled_slide(deck, method.TITLE, method.INTRODUCTION))
    file = BytesIO()
    deck.save(file)
    return file.getvalue()


def _add_slide(deck: Any, heading: Heading, before: str = "") -> Any:
    text = f"{heading.place}. All times are local: {heading.zone}."
    if heading.issued:
        text += f" Forecast issued {heading.issued}."
    if heading.detail:
        text += f" {heading.detail}"
    return _titled_slide(deck, before + heading.title, text)


def _titled_slide(deck: Any, name: str, text: str) -> Any:
    slide = deck.slides.add_slide(deck.slide_layouts[5])  # title only
    title = slide.shapes.title
    title.left, title.top = Inches(EDGE), Inches(0.15)
    title.width, title.height = Inches(WIDE - 2 * EDGE), Inches(0.4)
    _write(title.text_frame, name, 20, bold=True)
    _text(slide, EDGE, 0.52, WIDE - 2 * EDGE, 0.25, text, 11)
    return slide


def _write(
    frame: Any,
    text: str,
    size: float,
    *,
    bold: bool = False,
    color: RGBColor = BLACK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    edged: bool = False,
) -> None:
    """Fill a frame with lines of text, without the default padding."""
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(0.03)
    frame.margin_top = frame.margin_bottom = Inches(0.01)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.text = text
    for paragraph in frame.paragraphs:
        paragraph.alignment = align
        for run in paragraph.runs:
            run.font.size, run.font.bold = Pt(size), bold
            run.font.color.rgb = color
            if edged:
                run.font.fill._xPr.find("{*}solidFill").addnext(parse_xml(EDGED))


def _text(
    slide: Any, x: float, y: float, w: float, h: float, text: str, size: float, **style
) -> None:
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    _write(box.text_frame, text, size, **style)


def _fill(fill: Any, color: str | None) -> None:
    """A solid color, or stripes for no data."""
    if color is not None:
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(color)
        return
    fill.patterned()
    fill.pattern = MSO_PATTERN.WIDE_UPWARD_DIAGONAL
    fill.fore_color.rgb = RGBColor(0xDA, 0xDA, 0xDA)
    fill.back_color.rgb = WHITE


def _box(slide: Any, x: float, y: float, w: float, h: float, color: str | None) -> None:
    box = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    _fill(box.fill, color)
    box.line.color.rgb = RGBColor(0x76, 0x76, 0x76)
    box.line.width = Pt(0.5)
    box.shadow.inherit = False


def _key(
    slide: Any, y: float, entries: list[tuple[str | None, str]], letters: str = ""
) -> None:
    for n, (color, name) in enumerate(entries):
        x = EDGE + n * 1.6
        _box(slide, x, y + 0.03, 0.28, 0.16, color)
        if letters:
            ink = WHITE if color == LEVEL_FILLS[Level.RED] else BLACK
            letter = letters.split()[n]
            _text(
                slide,
                x,
                y + 0.03,
                0.28,
                0.16,
                letter,
                8,
                bold=True,
                color=ink,
                edged=color is None,
                align=PP_ALIGN.CENTER,
            )
        _text(slide, x + 0.32, y, 1.25, 0.22, name, 10)


# Weather slide


def _weather_slide(slide: Any, chart: WeatherChart) -> None:
    below = _table(slide, chart, chart.rows)
    _notes(slide, below, chart.notes)


def _effects_slide(slide: Any, chart: WeatherChart) -> None:
    below = _table(slide, chart, chart.effects)
    colors = [(LEVEL_FILLS.get(level), name) for level, name in LEVEL_KEY.items()]
    _key(slide, below, colors, " ".join(LETTERS[level] for level in LEVEL_KEY))
    _notes(slide, below + 0.26, chart.effect_notes)


def _notes(slide: Any, y: float, notes: list[str]) -> None:
    _text(slide, EDGE, y, WIDE - 2 * EDGE, NOTES_HEIGHT, "\n".join(notes), 9)


def _table(slide: Any, chart: WeatherChart, rows: list[Row]) -> float:
    """Draws the rows under the dates, and returns where the space below begins."""
    columns = 1 + 2 * len(chart.dates)
    width = (WIDE - 2 * EDGE - NAME_WIDTH) / (columns - 1)
    size, heights = _fitted(rows, width)
    if sum(heights) > TABLE_SPACE:
        rows = _without_originals(rows)
        size, heights = _fitted(rows, width)
    shape = slide.shapes.add_table(
        len(rows) + 2,
        columns,
        Inches(EDGE),
        Inches(TABLE_TOP),
        Inches(WIDE - 2 * EDGE),
        Inches(sum(heights)),
    )
    table = shape.table
    style = shape._element.graphic.graphicData.tbl.tblPr
    style.find("{*}tableStyleId").text = GRID_STYLE
    table.first_row = table.horz_banding = False
    for n, column in enumerate(table.columns):
        column.width = Inches(width if n else NAME_WIDTH)
    for table_row, height in zip(table.rows, heights, strict=True):
        table_row.height = Inches(height)

    _name(table.cell(0, 0), "Date")
    _name(table.cell(1, 0), "Period")
    for n, date in enumerate(chart.dates):
        _header(_merged(table, 0, 1 + 2 * n, 2), date, 11)
        for half, period in enumerate(chart.periods):
            _header(table.cell(1, 1 + 2 * n + half), period, 9)
    for r, row in enumerate(rows, start=2):
        _name(table.cell(r, 0), row.name)
        c = 1
        for cell in row.cells:
            _cell(_merged(table, r, c, cell.span), cell, size)
            if cell.picture:
                # Only used in the first row, whose place does not depend on others.
                x = EDGE + NAME_WIDTH + (c - 0.5) * width
                _picture(slide, cell.picture, x, TABLE_TOP + 2 * HEADER_HEIGHT + 0.03)
            c += cell.span
    return TABLE_TOP + sum(heights) + 0.08


def _fitted(rows: list[Row], width: float) -> tuple[float, list[float]]:
    """The largest text size at which the table fits, and the row heights."""
    size = float(LARGEST)
    while True:
        heights = [HEADER_HEIGHT, HEADER_HEIGHT]
        for row in rows:
            tallest = max(_text_height(c, width * c.span, size) for c in row.cells)
            picture = PICTURE_ROOM if any(c.picture for c in row.cells) else 0
            text = max(tallest, NAME_SIZE * LINE / 72)
            heights.append(0.06 + text + picture)
        if sum(heights) <= TABLE_SPACE or size <= SMALLEST:
            return size, heights
        size -= 0.5


def _without_originals(rows: list[Row]) -> list[Row]:
    """With many edits there is only room to mark them. The page has the originals."""

    def shorter(cell: Cell) -> Cell:
        return replace(cell, small=tuple(s.split(", was ")[0] for s in cell.small))

    return [Row(row.name, [shorter(cell) for cell in row.cells]) for row in rows]


def _small(size: float) -> float:
    return max(SMALLEST, size - 1)


def _merged(table: Any, row: int, column: int, span: int) -> Any:
    cell = table.cell(row, column)
    if span > 1:
        cell.merge(table.cell(row, column + span - 1))
    return cell


def _name(cell: Any, text: str) -> None:
    _write(cell.text_frame, text, NAME_SIZE, bold=True)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    _margins(cell)
    _fill(cell.fill, SHADE)


def _header(cell: Any, text: str, size: float) -> None:
    _write(cell.text_frame, text, size, bold=True, align=PP_ALIGN.CENTER)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    _margins(cell)
    _fill(cell.fill, SHADE)


def _margins(cell: Any) -> None:
    cell.margin_left = cell.margin_right = Inches(0.04)
    cell.margin_top = cell.margin_bottom = Inches(0.02)


def _cell_lines(cell: Cell) -> list[str]:
    lines = list(cell.lines)
    if cell.wind_from is not None:
        lines[0] = f"{ARROWS[round(cell.wind_from / 45) % 8]} {lines[0]}"
    return [*lines, *cell.small]


def _cell(target: Any, cell: Cell, size: float) -> None:
    color = WHITE if cell.level == Level.RED else BLACK
    lines = _cell_lines(cell)
    text = "\n".join(["\u00a0", *lines] if cell.picture else lines)
    rated = cell.level is not None
    _write(
        target.text_frame,
        text,
        size,
        bold=rated,
        color=color,
        align=PP_ALIGN.CENTER,
        edged=cell.level == Level.UNKNOWN,
    )
    if cell.picture:
        # A tall blank line keeps room for it, whatever the row's height becomes.
        blank = target.text_frame.paragraphs[0]
        blank.runs[0].font.size = Pt(PICTURE_ROOM * 72 / 1.2)
    small = target.text_frame.paragraphs[-len(cell.small) :] if cell.small else ()
    for paragraph in small:
        for run in paragraph.runs:
            run.font.size, run.font.bold = Pt(_small(size)), False
    target.vertical_anchor = MSO_ANCHOR.TOP if cell.picture else MSO_ANCHOR.MIDDLE
    _margins(target)
    if cell.level is not None:
        _fill(target.fill, LEVEL_FILLS.get(cell.level))


def _text_height(cell: Cell, width: float, size: float) -> float:
    """Roughly, in inches, allowing for wrapping."""
    lines = _cell_lines(cell)
    usual = len(lines) - len(cell.small)
    points = 0.0
    for n, line in enumerate(lines):
        line_size = size if n < usual else _small(size)
        fits = max(int((width - 0.08) * 72 / (line_size * 0.5)), 1)
        points += line_size * (len(wrap(line, fits)) or 1)
    return points * LINE / 72


def _picture(slide: Any, name: str, x: float, top: float) -> None:
    """A weather picture centred on x."""
    width = PICTURE_HEIGHT * 48 / 34
    place = (Inches(n) for n in (x - width / 2, top, width, PICTURE_HEIGHT))
    slide.shapes.add_picture(str(PICTURES / f"{name}.png"), *place).name = name


# Light slide


def _light_slide(slide: Any, chart: LightChart) -> None:
    across = (WIDE - 2 * EDGE) / DRAWING_WIDTH  # inches for each unit of the drawing
    row_height = min(5.7 / len(chart.rows), 1.12)
    for n, row in enumerate(chart.rows):
        _night(slide, row, 0.85 + n * row_height, across, row_height / ROW_HEIGHT)
    below = 0.85 + len(chart.rows) * row_height + 0.05
    colors = [(LIGHT_FILLS.get(light), name) for light, name in LIGHT_KEY.items()]
    _key(slide, below, colors)
    _text(slide, EDGE, below + 0.24, WIDE - 2 * EDGE, 0.4, "\n".join(chart.notes), 9)


def _night(slide: Any, row: NightRow, top: float, across: float, down: float) -> None:
    bar_top = top + BAR_TOP * down
    for bar in row.bars:
        x, width = EDGE + bar.x * across, bar.width * across
        _box(slide, x, bar_top, width, BAR_HEIGHT * down, LIGHT_FILLS.get(bar.light))
    for tick in row.ticks:
        x = Inches(EDGE + tick * across)
        line = slide.shapes.add_connector(
            MSO_CONNECTOR.STRAIGHT,
            x,
            Inches(bar_top - 4 * down),
            x,
            Inches(bar_top),
        )
        line.line.color.rgb = RGBColor(0x76, 0x76, 0x76)
        line.line.width = Pt(0.75)
    _moon(slide, row, EDGE + MOON_X * across, top + MOON_Y * down, down)
    size = max(SMALLEST, min(10, 14 * down * 72 / 1.25))
    height = size * 1.25 / 72
    for label in row.labels:
        width = len(label.text) * size * 0.65 / 72 + 0.08
        x = EDGE + label.x * across
        x -= {"start": 0, "middle": width / 2, "end": width}[label.anchor]
        # A label's y is its baseline, which is about 4 units below its middle.
        y = top + (label.y - 4) * down - height / 2
        _text(
            slide,
            x,
            y,
            width,
            height,
            label.text,
            size,
            bold=label.bold,
            color=WHITE if label.color == "white" else BLACK,
            edged=label.color == "dark",
            align=ALIGN[label.anchor],
        )


def _moon(slide: Any, row: NightRow, x: float, y: float, scale: float) -> None:
    pixels = 12  # for each unit of the drawing
    middle = (MOON_RADIUS + 1) * pixels
    image = Image.new("RGBA", (2 * middle, 2 * middle))
    draw = ImageDraw.Draw(image)
    edge = MOON_RADIUS * pixels
    draw.circle((middle, middle), edge, "#444444", "#767676", width=pixels // 2)
    draw.polygon(
        [(middle + a * pixels, middle + b * pixels) for a, b in row.moon], "#ffffff"
    )
    draw.circle((middle, middle), edge, None, "#767676", width=pixels // 2)
    file = BytesIO()
    image.resize((middle, middle), Image.Resampling.LANCZOS).save(file, "PNG")
    size = 2 * (MOON_RADIUS + 1) * scale
    place = (Inches(n) for n in (x - size / 2, y - size / 2, size, size))
    slide.shapes.add_picture(file, *place).name = row.moon_name


# Method slide


def _method_slide(slide: Any) -> None:
    top, left_width, gap = 0.95, 6.9, 0.25
    row_height = 0.26
    rows = len(method.FORMULAS) + 1
    shape = slide.shapes.add_table(
        rows,
        3,
        Inches(EDGE),
        Inches(top),
        Inches(left_width),
        Inches(rows * row_height),
    )
    table = shape.table
    style = shape._element.graphic.graphicData.tbl.tblPr
    style.find("{*}tableStyleId").text = GRID_STYLE
    table.first_row = table.horz_banding = False
    for column, width in zip(table.columns, (1.75, 4.4, 0.75), strict=True):
        column.width = Inches(width)
    for n, text in enumerate(("What", "Formula", "Source")):
        _name(table.cell(0, n), text)
    for r, formula in enumerate(method.FORMULAS, start=1):
        _name(table.cell(r, 0), formula.name)
        source = " ".join(f"[{n}]" for n in formula.sources)
        for c, text in ((1, formula.text), (2, source)):
            cell = table.cell(r, c)
            _write(cell.text_frame, text, 10)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            _margins(cell)
    for row in table.rows:
        row.height = Inches(row_height)
    below = top + rows * row_height + 0.1
    notes = "\n".join((method.SYMBOLS, method.VALUES, method.LIMITS))
    _text(slide, EDGE, below, left_width, 1.9, notes, 9)

    x = EDGE + left_width + gap
    width = WIDE - EDGE - x
    _text(slide, x, top, width, row_height, "Works cited", 12, bold=True)
    box = slide.shapes.add_textbox(
        Inches(x), Inches(top + row_height), Inches(width), Inches(5.9)
    )
    frame = box.text_frame
    works = [f"[{n}] {work.text}" for n, work in enumerate(method.WORKS, start=1)]
    _write(frame, "\n".join(works), 9)
    frame.vertical_anchor = MSO_ANCHOR.TOP
    for n, (paragraph, work) in enumerate(
        zip(frame.paragraphs, method.WORKS, strict=True), start=1
    ):
        paragraph.space_after = Pt(2)
        if work.link:
            before, title, after = work.parts
            paragraph.runs[0].text = f"[{n}] {before}"
            for text, link in ((title, work.link), (after, None)):
                run = paragraph.add_run()
                run.text = text
                run.font.size = Pt(9)
                run.font.color.rgb = BLACK
                if link:
                    run.hyperlink.address = link
