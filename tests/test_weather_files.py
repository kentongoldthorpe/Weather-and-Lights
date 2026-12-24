"""Files shared with COA Builder, values typed in, and edits."""

import datetime as dt
import html
import re
from io import BytesIO
from pathlib import Path

import pytest
from pptx import Presentation

from weather_light.adapters.thresholds import load_thresholds
from weather_light.adapters.weather_files import (
    HALF_DAY_COLUMNS,
    FileWeatherSource,
    WeatherFileError,
    read_weather_file,
)
from weather_light.core.effects import Level
from weather_light.core.feels_like import (
    dew_point,
    heat_index,
    humidity_at,
    wind_chill,
)
from weather_light.core.half_days import rate_half

SHARED = Path(__file__).parent / "exchange" / "half-days.csv"  # COA Builder has it too
PLACE = {"lat": "43.6135", "lon": "-116.2035", "time_zone": "America/Boise"}
BOISE = (43.6135, -116.2035, "America/Boise")
ASK = {**PLACE, "start": "2026-12-22", "days": "2"}
SYSTEMS = {system.name: system for system in load_thresholds().system}


def celsius(fahrenheit):
    return (fahrenheit - 32) / 1.8


def find(pattern, text):
    match = re.search(pattern, text, re.DOTALL)
    assert match is not None
    return match[1]


def original(page):
    return html.unescape(find(r'name="original" value="([^"]*)"', page))


def shown(page):
    """The weather chart, without the form that has the file in it."""
    return page[page.index('<section class="chart weather">') : page.index('id="data"')]


def edit(client, path="/open", confirmed="yes", **cells):
    page = client.get("/", params=ASK).text
    names = {f"edit/2026-12-22/1/{name}": value for name, value in cells.items()}
    sent = {**ASK, "original": original(page), "confirmed": confirmed, **names}
    return client.post(path, data=sent)


@pytest.mark.parametrize(
    ("fahrenheit", "humidity", "expected"),
    # From the National Weather Service's heat index chart.
    [(90, 70, 105), (100, 50, 118), (86, 90, 105), (80, 40, 80)],
)
def test_heat_index_matches_the_published_chart(fahrenheit, humidity, expected):
    found = heat_index(celsius(fahrenheit), humidity) * 1.8 + 32
    assert abs(found - expected) <= 1


@pytest.mark.parametrize(
    ("fahrenheit", "mph", "expected"),
    # From the National Weather Service's wind chill chart.
    [(30, 10, 21), (0, 15, -19), (-20, 30, -53), (40, 5, 36)],
)
def test_wind_chill_matches_the_published_chart(fahrenheit, mph, expected):
    found = wind_chill(celsius(fahrenheit), mph * 1.609344) * 1.8 + 32
    assert abs(found - expected) <= 0.6


def test_dew_point_and_humidity_are_opposites():
    assert dew_point(20, 100) == pytest.approx(20)
    assert humidity_at(30, dew_point(30, 45)) == pytest.approx(45)


def test_an_hourly_file_gives_the_same_chart(client):
    page = client.get("/", params=ASK).text
    file = original(page)
    again = client.post("/open", files={"file": ("w.csv", file)}).text
    assert shown(again) == shown(page)
    assert "saved forecast, not a new one" in again
    saved = client.post("/open/hourly.csv", data={"original": file})
    assert saved.text == file


def test_a_half_day_file_is_never_rated_better_than_the_hours(client):
    page = client.get("/", params=ASK).text
    saved = client.post("/open/half-day.csv", data={"original": original(page)})
    assert saved.headers["content-type"].startswith("text/csv")
    assert saved.text.splitlines()[1] == ",".join(HALF_DAY_COLUMNS)
    again = client.post("/open", files={"file": ("w.csv", saved.text)}).text
    assert "From half-day values." in again
    assert "Crossover has no data" in again

    order = [level.value for level in (Level.GREEN, Level.AMBER, Level.RED)]
    pattern = r'<td class="(green|amber|red|unknown)'
    pairs = zip(
        re.findall(pattern, shown(page)), re.findall(pattern, shown(again)), strict=True
    )
    for before, after in pairs:
        if "unknown" not in (before, after):
            assert order.index(after) >= order.index(before)


def test_reads_the_file_shared_with_coa_builder():
    file = read_weather_file(SHARED.read_text())
    days = FileWeatherSource(file).get_weather(*BOISE, dt.date(2026, 12, 24), 2)
    morning, evening = days[0].morning, days[0].evening
    assert morning.wind_kph == pytest.approx(17 * 1.852)  # the higher end of 3 - 17 kt
    assert morning.visibility_m == 3000  # and the lower end of 3 - 5 km
    assert morning.wind_direction_deg == 315
    assert morning.weather == ["freezing rain"]
    assert morning.precip_mm == 0  # a trace
    assert evening.ceiling_m is None and "ceiling_m" in evening.sources
    assert "humidity_pct" not in evening.sources
    assert (days[0].high_c, days[0].low_c) == (4, -3)
    assert days[1].evening.sources == {}  # not in the file
    helicopter = rate_half(SYSTEMS["Helicopter"], morning, [])
    assert (helicopter.level, helicopter.codes) == (Level.RED, ["P"])
    assert helicopter.spans == []


def test_a_file_from_a_spreadsheet_is_read():
    text = '\ufeff"# weather-light 1; lat=43.6",,,\r\nDate,Period,Wind_kt,\r\n'
    file = read_weather_file(text + "24 DEC 26,pm,12,\r\n,,,\r\n")
    assert file.about == {"lat": "43.6"}
    assert list(file.half_days) == [(dt.date(2026, 12, 24), 1)]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("", "empty"),
        ("a,b\n1,2", "Row 1 needs"),
        ("date,bmnt\n2026-12-24,0600", "light file"),
        ("date,period,crossover\n2026-12-24,AM,1", "crossover is not known"),
        ("date,period,wind_kt\n2026-12-24,AM,strong", "'strong' is not a number"),
        ("date,period,wind_kt\n2026-12-24,noon,5", "Row 2, period"),
        ("date,period,wind_kt\n2026-13-24,AM,5", "Row 2, date"),
        ("date,period,wind_kt\n2026-12-24,AM,-5", "use 0 to 250"),
        ("date,period\n2026-12-24,AM\n2026-12-24,AM", "Row 3: this half day is there"),
        ("date,period,wind_kt,wind_mph\n2026-12-24,AM,5,5", "one unit"),
        ("date,period,wind_kt,gust_kt\n2026-12-24,AM,20,5", "gusts are below"),
        ("date,period,temp_max_c,temp_min_c\n2026-12-24,AM,1,5", "lowest temperature"),
        ("date,period,precip\n2026-12-24,AM,frogs", "use one of none"),
        ("time,temp_c\n2026-12-24T13:00,5", "UTC offset"),
        ("time,temp_c\n", "no rows"),
        ("x" * 300_000, "too large"),
    ],
)
def test_problems_in_a_file_are_explained(text, problem):
    with pytest.raises(WeatherFileError, match=re.escape(problem)):
        read_weather_file(text)


def test_heat_uses_the_dew_point_not_the_dampest_hour():
    # 100 percent humidity at dawn does not last to the heat of the afternoon.
    row = "2026-07-24,PM,35,20,5,95,{}"
    header = "date,period,temp_max_c,temp_min_c,wind_kt,humidity_pct,dew_c"
    levels = []
    for dew in ("12", ""):
        file = read_weather_file(f"{header}\n{row.format(dew)}")
        day = FileWeatherSource(file).get_weather(*BOISE, dt.date(2026, 7, 24), 1)[0]
        levels.append(rate_half(SYSTEMS["Personnel"], day.evening, []).level)
    assert levels == [Level.AMBER, Level.RED]


def test_a_file_needs_a_place(client):
    file = {"file": ("w.csv", SHARED.read_text())}
    answer = client.post("/open", files=file)
    assert answer.status_code == 422
    assert "does not say where it is for" in answer.text
    answer = client.post("/open", files=file, data=PLACE)
    assert answer.status_code == 200
    assert "This weather is from a file" in answer.text


def test_other_files_are_refused_on_the_page(client):
    for content in (b"\xff\xfe\x00PK", b""):
        answer = client.post("/open", files={"file": ("w.xlsx", content)}, data=PLACE)
        assert answer.status_code == 422
        assert 'role="alert"' in answer.text


def test_edits_win_and_are_marked(client):
    page = edit(client, wind_kt="50", gust_kt="60", vis_sm="0.25", ceiling_ft="400")
    chart = html.unescape(shown(page.text))
    assert page.status_code == 200
    assert "50G60 kt" in chart and "edited, was" in chart
    assert "with some edited by hand" in chart
    assert "Crossover is from the original hours" in chart
    helicopter = find(r"Helicopter</th>(.*?)</tr>", chart)
    assert "R: C/V/W" in helicopter


def test_the_original_is_kept_under_edits(client):
    before = original(client.get("/", params=ASK).text)
    page = edit(client, wind_kt="50", gust_kt="60").text
    assert original(page) == before
    assert 'value="50"' in page
    data = {**ASK, "original": before, "remove": "yes"}
    data["edit/2026-12-22/1/wind_kt"] = "50"
    assert "edited, was" not in client.post("/open", data=data).text


@pytest.mark.parametrize("path", ["/open", "/open/slides", "/open/half-day.csv"])
def test_edits_over_the_original_need_a_yes(client, path):
    answer = edit(client, path, confirmed="", wind_kt="50", gust_kt="60")
    assert answer.status_code == 422
    assert "authoritative over the original" in answer.text
    assert "edited, was" not in shown(answer.text)
    assert 'value="50"' in answer.text  # still there to confirm


def test_the_page_asks_before_edits_replace_the_original(client):
    page = client.get("/", params=ASK).text
    dialog = find(r"<dialog(.*?)</dialog>", page)
    assert "authoritative over the original" in dialog
    assert "Go back" in dialog and "Yes, use my edits" in dialog


def test_typing_the_original_value_is_not_an_edit(client):
    page = client.get("/", params=ASK).text
    name = "edit/2026-12-22/1/wind_kt"
    value = find(rf'name="{name}".*?data-original="([^"]+)"', page)
    answer = edit(client, confirmed="", wind_kt=value)
    assert answer.status_code == 200
    assert "edited, was" not in answer.text


def test_mistakes_in_edits_are_explained(client):
    answer = edit(client, wind_kt="lots", temp_min_f="90")
    assert answer.status_code == 422
    assert "Tue 22 Dec 1200-2400, Wind, kt" in answer.text


def test_edited_marks_go_with_the_file(client):
    file = edit(client, "/open/half-day.csv", wind_kt="50", gust_kt="60").text
    assert "edited=2026-12-22/1200-2400/wind_kt+gust_kt" in file.splitlines()[0]
    again = client.post("/open", files={"file": ("w.csv", file)}).text
    assert "<small>edited</small>" in shown(again)


def test_an_edit_can_only_be_for_a_whole_half_day():
    source = FileWeatherSource(read_weather_file(SHARED.read_text()))
    hours = source.get_hours(*BOISE, dt.date(2026, 12, 24))
    assert len(hours) == 24 and not any(hour.sources for hour in hours)


def test_weather_can_be_typed_in_anywhere_without_asking(client):
    kabul = {"lat": "34.5", "lon": "69.2", "time_zone": "Asia/Kabul"}
    sent = {**kabul, "start": "2026-12-22", "days": "1"}
    page = client.post("/type", data=sent)
    assert page.status_code == 200
    assert "typed in" in page.text and "<details open>" in page.text
    cells = {"edit/2026-12-22/0/wind_kt": "50", "edit/2026-12-22/0/precip": "none"}
    page = client.post("/open", data={**sent, "original": original(page.text), **cells})
    assert page.status_code == 200
    chart = shown(page.text)
    assert "50 kt" in chart and "edited, was" not in chart
    assert "R: W" in chart


def test_light_file_has_local_times(client):
    page = client.get("/", params=ASK).text
    file = client.post("/open/light.csv", data={"original": original(page)}).text
    lines = file.splitlines()
    assert lines[1] == "date,bmnt,sunrise,sunset,eent,moonrise,moonset,illum_pct"
    assert re.match(r"2026-12-22,07\d\d,08\d\d,17\d\d,18\d\d,", lines[2])
    assert len(lines) == 4


def test_slides_have_the_edits(client):
    answer = edit(client, "/open/slides", wind_kt="50", gust_kt="60")
    slide = Presentation(BytesIO(answer.content)).slides[0]
    table = next(shape.table for shape in slide.shapes if shape.has_table)
    text = "\n".join(cell.text for row in table.rows for cell in row.cells)
    assert "50G60 kt" in text and "edited, was" in text


def test_text_in_a_file_is_escaped(client):
    row = "2026-12-24,AM,<script>alert(1)</script>"
    file = {"file": ("w.csv", f"date,period,notes\n{row}")}
    page = client.post("/open", files=file, data=PLACE).text
    assert "<script>alert" not in page


@pytest.mark.parametrize("kind", ["edited", "half days"])
def test_slides_fit_with_everything_edited_or_from_half_days(client, kind):
    ask = {**ASK, "days": "7"}
    file = original(client.get("/", params=ask).text)
    values = {
        **{"wind_kt": "30", "gust_kt": "50", "wind_dir": "NNW", "vis_sm": "0.25"},
        **{"ceiling_ft": "400", "cloud_pct": "99", "precip": "freezing rain"},
        **{"precip_in": "0.5", "temp_max_f": "60", "temp_min_f": "5"},
        "humidity_pct": "99",
    }
    cells = {
        f"edit/2026-12-{day}/{half}/{name}": value
        for day in range(22, 29)
        for half in (0, 1)
        for name, value in values.items()
    }
    if kind == "half days":
        file = client.post("/open/half-day.csv", data={"original": file}).text
        cells = {}
    sent = {**ask, "original": file, "confirmed": "yes", **cells}
    answer = client.post("/open/slides", data=sent)
    assert answer.status_code == 200
    deck = Presentation(BytesIO(answer.content))
    for slide in deck.slides:
        for shape in slide.shapes:
            assert shape.top + shape.height <= deck.slide_height
