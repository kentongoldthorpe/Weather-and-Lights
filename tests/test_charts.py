import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from weather_light.adapters.api import app, light_source, weather_source
from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.nws_weather import NwsWeatherSource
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
    page = client.get("/chart/light", params={**params, "start": "2026-12-22"}).text
    assert "moon: no data" in page


def test_polar_summer_is_unknown_without_any_sun_events():
    spans = night(UTQIAGVIK, dt.date(2026, 6, 21)).spans
    assert [span.light for span in spans] == [Light.UNKNOWN]


@pytest.fixture
def client(monkeypatch):
    def handler(request):
        kind = "point" if request.url.path.startswith("/points/") else "grid"
        body = json.loads((SAVED / f"boise_{kind}.json").read_text())
        return httpx.Response(200, json=body)

    source = NwsWeatherSource(httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setitem(app.dependency_overrides, light_source, AstralLightSource)
    monkeypatch.setitem(app.dependency_overrides, weather_source, lambda: source)
    return TestClient(app)


def test_light_page(client):
    page = client.get("/chart/light", params={**BOISE, "start": "2026-12-20"}).text
    assert "America/Boise (UTC-07:00)" in page
    assert page.count("SS 17") == 5


def test_weather_page(client):
    page = client.get("/chart/weather", params={**BOISE, "start": "2026-12-22"}).text
    assert "Forecast issued <strong>21 Dec 1635" in page
    row = re.search(r'scope="row">Helicopter</th>(.*?)</tr>', page)
    assert row is not None
    cells = re.findall(r'class="effect (\w+)', row[1])
    assert len(cells) == 10
    # Ceiling and visibility end on the 23rd, so nothing is green after that.
    assert cells[2] == "green"
    assert "green" not in cells[3:]
    assert "turbulence" in page


def test_only_timed_near_the_forecast(client):
    page = client.get("/chart/weather", params={**BOISE, "start": "2026-12-25"}).text
    assert "<small>" not in page
