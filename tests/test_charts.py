import datetime as dt
import html
import re
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from pptx import Presentation
from pptx.enum.dml import MSO_FILL

from weather_light.adapters import chart_data, method
from weather_light.adapters.api import app, weather_source
from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.nws_weather import NwsWeatherSource
from weather_light.adapters.slides import LEVEL_FILLS, LIGHT_FILLS, PICTURES
from weather_light.core.models import WeatherHour, WeatherItem, WeatherPeriod
from weather_light.core.timeline import MARGIN, Light, nights

SAVED = Path(__file__).parent / "nws"
WARSAW = (52.1656, 20.9669, "Europe/Warsaw")
UTQIAGVIK = (71.29, -156.79, "America/Anchorage")
BOISE = {"lat": 43.6135, "lon": -116.2035, "time_zone": "America/Boise"}


def night(place, evening):
    rows = AstralLightSource().get_light(
        *place, evening - dt.timedelta(days=MARGIN), 2 + 2 * MARGIN
    )
    found = nights(rows, ZoneInfo(place[2]))
    assert len(found) == 1
    return found[0]


def test_night_matches_the_manual_an_hour_later():
    # Figure 4-16, which is in UTC+1 although Warsaw was at UTC+2.
    warsaw = night(WARSAW, dt.date(2014, 9, 27))
    manual = {"sunset": 1723, "eent": 1837, "bmnt": 418, "sunrise": 532}
    for name, clock in manual.items():
        when = warsaw.events[name].astimezone(dt.timezone(dt.timedelta(hours=1)))
        minutes = when.hour * 60 + when.minute
        assert abs(minutes - (clock // 100 * 60 + clock % 100)) <= 2
    assert abs(warsaw.moon_illum_pct - 12) <= 2


def test_night_goes_from_noon_to_noon_without_gaps():
    spans = night(WARSAW, dt.date(2014, 10, 1)).spans
    assert [span.light for span in spans] == [
        Light.DAY,
        Light.TWILIGHT,
        Light.MOONLIGHT,
        Light.NIGHT,
        Light.TWILIGHT,
        Light.DAY,
    ]
    assert spans[0].start == dt.datetime(2014, 10, 1, 10, tzinfo=dt.UTC)
    assert spans[-1].end - spans[0].start == dt.timedelta(days=1)
    assert all(a.end == b.start for a, b in zip(spans, spans[1:], strict=False))


def test_polar_winter_has_no_sunlight():
    # The moon neither rises nor sets for days, so it is not known to be up.
    spans = night(UTQIAGVIK, dt.date(2026, 12, 22)).spans
    assert {span.light for span in spans} == {Light.TWILIGHT, Light.UNKNOWN}


def test_page_does_not_guess_where_the_moon_is(client):
    lat, lon, time_zone = UTQIAGVIK
    params = {"lat": lat, "lon": lon, "time_zone": time_zone, "days": 1}
    page = client.get("/", params={**params, "start": "2026-12-22"}).text
    assert "moon: no data" in page


def test_polar_summer_is_unknown_without_any_sun_events():
    spans = night(UTQIAGVIK, dt.date(2026, 6, 21)).spans
    assert [span.light for span in spans] == [Light.UNKNOWN]


def ask(client, path="/", **changes):
    return client.get(path, params={**BOISE, "start": "2026-12-22", **changes})


def test_form_comes_first(client):
    page = client.get("/").text
    assert '<form action="/" method="get">' in page
    assert "<option>America/Boise</option>" in page
    assert '<section class="chart' not in page


def test_form_keeps_what_was_entered(client):
    page = ask(client, days=3).text
    assert 'value="43.6135"' in page and 'value="America/Boise"' in page
    assert "<option selected>3</option>" in page


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"lat": "95"}, "Latitude: "),
        ({"time_zone": "Mars/Base"}, "Time zone: unknown time zone"),
        ({"start": "soon"}, "First day: "),
        ({"days": "8"}, "Days: "),
    ],
)
@pytest.mark.parametrize("path", ["/", "/slides"])
def test_mistakes_are_explained_on_the_form(client, path, changes, message):
    response = ask(client, path, **changes)
    assert response.status_code == 422
    assert message in response.text and "<form" in response.text


def test_input_is_escaped(client):
    page = ask(client, time_zone='"><script>alert(1)</script>').text
    assert "<script>alert" not in page


def test_light_chart(client):
    page = ask(client).text
    assert "America/Boise (UTC-07:00)" in page
    assert len(re.findall(r">SS 17\d\d</text>", page)) == 5


def test_light_times_are_also_in_a_table(client):
    page = ask(client).text
    table = re.search(r'<details class="times">(.*?)</details>', page, re.DOTALL)
    assert table is not None
    rows = re.findall(r'scope="row">(.*?)</tr>', table[1], re.DOTALL)
    assert len(rows) == 5 and rows[0].startswith("22 Dec to 23 Dec")
    drawn = re.findall(r">(?:SS|EENT|BMNT|SR|MR|MS) (\d{4})</text>", page)
    listed = re.findall(r"<td>(\d{4})</td>", table[1])
    assert sorted(drawn) == sorted(listed)
    assert all("% " not in row and "%, " in row for row in rows)


def test_table_does_not_guess_where_the_moon_is():
    row = chart_data._night(
        night(UTQIAGVIK, dt.date(2026, 12, 22)), chart_data.Place(*UTQIAGVIK)
    )
    assert row.times[4:6] == ["no data", "no data"]


def test_light_bars_are_named_where_there_is_room():
    for day in range(1, 30):
        place = chart_data.Place(*WARSAW)
        row = chart_data._night(night(WARSAW, dt.date(2014, 9, day)), place)
        inside = [label for label in row.labels if label.y == chart_data.BAR_TOP + 20]
        inside = sorted((n for n in inside if n.anchor == "middle"), key=lambda n: n.x)
        half = [chart_data.LABEL_CHARACTER * len(n.text) / 2 for n in inside]
        ends = zip(inside, half, inside[1:], half[1:], strict=False)
        assert all(a.x + w <= b.x - v for a, w, b, v in ends)
        assert sum(label.text == "sunlight" for label in inside) == 2


def test_weather_chart(client):
    page = ask(client).text
    assert "<small>no C/V data</small>" in page
    assert "Forecast issued <strong>21 Dec 1635" in page
    row = re.search(r'scope="row">Helicopter</th>(.*?)</tr>', page, re.DOTALL)
    assert row is not None
    cells = re.findall(r'<td class="(\w+)', row[1])
    assert len(cells) == 10
    # Ceiling and visibility end on the 23rd, so nothing is green after that.
    assert cells[2] == "green"
    assert "green" not in cells[3:]
    assert "turbulence" in page
    row = re.search(r'scope="row">Crossover \(est.\)</th>(.*?)</tr>', page, re.DOTALL)
    assert row is not None and row[1].count("Thin ") == row[1].count("Thick ") == 5
    assert "Crossover is an estimate" in page


def test_only_timed_near_the_forecast(client):
    small = re.findall("<small>(.*?)</small>", ask(client, start="2026-12-25").text)
    small = [text for text in small if not text.startswith("wet")]
    assert small and all(text.startswith("no ") for text in small)


def picture(sky, *items):
    period = WeatherPeriod.model_construct(sky_cover_pct=sky)
    weather = [WeatherItem(kind=kind, coverage=chance) for kind, chance in items]
    hour = WeatherHour(start=dt.datetime(2026, 1, 1, tzinfo=dt.UTC), weather=weather)
    return chart_data._picture(period, [hour])


def test_picture_shows_the_worst_likely_weather_or_the_sky():
    assert picture(90, ("rain", "likely"), ("thunderstorms", "chance")) == "thunder"
    assert picture(90, ("rain", "likely"), ("thunderstorms", "isolated")) == "rain"
    assert picture(40, ("snow", "slight_chance")) == "partly"
    assert (picture(5), picture(90), picture(None)) == ("clear", "cloudy", "")


def test_every_picture_is_drawn(client):
    page = ask(client).text
    for name in {*chart_data.PICTURES.values(), "clear", "partly", "cloudy"}:
        assert f'<symbol id="{name}"' in page
        assert (PICTURES / f"{name}.png").exists()


def area(points):
    pairs = zip(points, [*points[1:], points[0]], strict=True)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in pairs)) / 2


@pytest.mark.parametrize("lit", [0.0, 0.14, 0.5, 0.85, 1.0])
def test_moon_is_drawn_with_the_right_part_lit(lit):
    disc = area(chart_data._moon_outline(1.0, True))
    outline = chart_data._moon_outline(lit, True)
    assert area(outline) / disc == pytest.approx(lit, abs=0.01)


def test_moon_is_lit_on_the_side_seen_from_each_hemisphere():
    # The moon was waxing on 27 September 2014, and waning two weeks later.
    def middle(lat, day):
        place = chart_data.Place(lat, 20.9669, "Europe/Warsaw")
        row = chart_data._night(night((lat, *WARSAW[1:]), day), place)
        return sum(x for x, _ in row.moon), row.moon_name

    waxing, name = middle(52, dt.date(2014, 9, 27))
    assert waxing > 0 and name.startswith("waxing crescent")
    waning, name = middle(52, dt.date(2014, 10, 11))
    assert waning < 0 and name.startswith("waning gibbous")
    assert middle(-35, dt.date(2014, 9, 27))[0] < 0


def test_light_is_shown_without_weather(client, monkeypatch):
    abroad = httpx.MockTransport(lambda request: httpx.Response(404, json={}))
    source = NwsWeatherSource(httpx.Client(transport=abroad))
    monkeypatch.setitem(app.dependency_overrides, weather_source, lambda: source)
    page = ask(client).text
    assert "No weather chart. The National Weather Service only covers" in page
    assert page.count('<section class="chart') == 1
    assert len(Presentation(BytesIO(ask(client, "/slides").content)).slides) == 1


def test_slides_have_an_editable_table_with_the_same_content(client):
    response = ask(client, "/slides")
    disposition = response.headers["content-disposition"]
    assert disposition == 'attachment; filename="weather-light-2026-12-22.pptx"'
    weather, effects, light, _ = Presentation(BytesIO(response.content)).slides
    names = [shape.name for shape in weather.shapes]
    assert sum(name in ("clear", "partly", "cloudy", "snow") for name in names) == 10
    assert sum("% lit" in shape.name for shape in light.shapes) == 5
    table = next(shape.table for shape in weather.shapes if shape.has_table)
    assert len(table.columns) == 11
    table = next(shape.table for shape in effects.shapes if shape.has_table)
    rows = {row.cells[0].text: row.cells for row in table.rows}
    assert len(table.columns) == 11
    assert rows["Helicopter"][3].text == "G"
    assert rows["Helicopter"][4].text == "ND: C/V"
    assert rows["Helicopter"][4].fill.type == MSO_FILL.PATTERNED
    texts = [s.text_frame.text for s in light.shapes if s.has_text_frame]
    assert sum(text.startswith("SS 17") for text in texts) == 5


@pytest.mark.parametrize("days", [1, 7])
def test_slides_fit_the_page(client, days):
    deck = Presentation(BytesIO(ask(client, "/slides", days=days).content))
    for slide in deck.slides:
        for shape in slide.shapes:
            assert shape.left >= 0 and shape.top >= 0
            assert shape.left + shape.width <= deck.slide_width
            assert shape.top + shape.height <= deck.slide_height


def test_old_addresses_lead_to_the_page(client):
    response = client.get("/chart/light?lat=1&lon=2", follow_redirects=False)
    assert response.headers["location"] == "/?lat=1&lon=2"


def test_style_and_script_are_served(client):
    for name in ("style.css", "app.js"):
        assert client.get(f"/static/{name}").status_code == 200


def lightness(color):
    """CIE L*, which is how light a color is when printed in gray."""
    parts = [int(color[n : n + 2], 16) / 255 for n in (0, 2, 4)]
    linear = [
        p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
    ]
    shares = (0.2126, 0.7152, 0.0722)
    return 116 * sum(a * b for a, b in zip(shares, linear, strict=True)) ** (1 / 3) - 16


@pytest.mark.parametrize("fills", [LEVEL_FILLS, LIGHT_FILLS])
def test_colors_can_be_told_apart_in_gray(client, fills):
    style = client.get("/static/style.css").text
    assert all(f"#{color.lower()}" in style for color in fills.values())
    levels = sorted(lightness(color) for color in fills.values())
    assert all(b - a >= 14 for a, b in zip(levels, levels[1:], strict=False))


def test_method_is_on_the_page_and_the_last_slide(client):
    page = html.unescape(ask(client).text)
    slide = Presentation(BytesIO(ask(client, "/slides").content)).slides[3]
    table = next(shape.table for shape in slide.shapes if shape.has_table)
    formulas = [row.cells[1].text for row in table.rows]
    texts = "\n".join(s.text_frame.text for s in slide.shapes if s.has_text_frame)
    for formula in method.FORMULAS:
        assert formula.text in page and formula.text in formulas
        assert formula.sources
        assert all(1 <= n <= len(method.WORKS) for n in formula.sources)
    text_only = re.sub(r"<[^>]+>", "", page)
    for work in method.WORKS:
        assert work.title in work.text
        assert work.text in text_only and work.text in texts
    links = {
        run.text: run.hyperlink.address
        for shape in slide.shapes
        if shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs
        for run in paragraph.runs
        if run.hyperlink.address
    }
    assert links == {work.title: work.link for work in method.WORKS if work.link}


def test_style_address_changes_with_the_file(client):
    page = client.get("/").text
    address = re.search(r'href="(/static/style.css\?v=\w+)"', page)
    assert address is not None and client.get(address[1]).status_code == 200
