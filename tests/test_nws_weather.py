import datetime as dt
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from weather_light.adapters.api import app, weather_source
from weather_light.adapters.expiring_cache import ExpiringCache
from weather_light.adapters.nws_weather import LAYERS, NwsWeatherSource
from weather_light.core.ports import OutsideCoverageError, WeatherSourceError

SAVED = Path(__file__).parent / "nws"
BOISE = (43.6135, -116.2035, "America/Boise")
DAY = dt.date(2026, 12, 22)  # local midnight is 07:00 UTC
POINT = json.loads((SAVED / "boise_point.json").read_text())
GRID = json.loads((SAVED / "boise_grid.json").read_text())


class Service:
    """A stand-in for the service that answers with one grid."""

    def __init__(self, grid=GRID):
        self.grid = grid
        self.status = 200
        self.paths = []

    def __call__(self, request):
        self.paths.append(request.url.path)
        body = POINT if request.url.path.startswith("/points/") else self.grid
        return httpx.Response(self.status, json=body)


def source_from(handler, **options):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return NwsWeatherSource(client, **options)


def grid(**layers):
    """A grid with (start, duration, value) blocks for the given fields."""
    properties: dict = {"updateTime": "2026-12-22T00:00:00+00:00"}
    for field, blocks in layers.items():
        name, unit = LAYERS[field]
        values = [
            {"validTime": f"{s}:00:00+00:00/{d}", "value": v} for s, d, v in blocks
        ]
        properties[name] = {"uom": unit, "values": values}
    return {"properties": properties}


def one_day(service_grid=GRID, day=DAY):
    return source_from(Service(service_grid)).get_weather(*BOISE, day, 1)[0]


def test_periods_are_local_half_days():
    row = one_day()
    assert row.morning.start == dt.datetime(2026, 12, 22, 7, tzinfo=dt.UTC)
    assert row.morning.end == dt.datetime(2026, 12, 22, 19, tzinfo=dt.UTC)
    assert row.evening.start == row.morning.end
    assert row.evening.end == dt.datetime(2026, 12, 23, 7, tzinfo=dt.UTC)


def test_reads_boise_forecast():
    row = one_day()
    assert row.issued == dt.datetime(2026, 12, 21, 23, 35, 48, tzinfo=dt.UTC)
    assert row.high_c is not None and row.low_c is not None
    assert row.low_c < row.high_c
    assert row.morning.ceiling_m == 1280.2  # 1280.16 at 15:00 UTC
    assert row.morning.visibility_m == 16093
    assert row.morning.weather == [
        "isolated light snow showers",
        "slight chance light snow showers",
    ]
    assert row.morning.partial == [] and row.evening.partial == []
    assert set(row.morning.sources.values()) == {"nws"}


def test_no_ceiling_is_supplied_but_empty():
    evening = one_day().evening  # -30.48 throughout
    assert evening.ceiling_m is None
    assert evening.sources["ceiling_m"] == "nws"


def test_high_and_low_cover_the_whole_day():
    temperatures = [
        ("2026-12-22T06", "PT1H", -20),  # the day before
        ("2026-12-22T07", "PT1H", -5),
        ("2026-12-22T08", "PT12H", 0),
        ("2026-12-22T20", "PT11H", 4.44),
        ("2026-12-23T07", "PT1H", 30),  # the day after
    ]
    row = one_day(grid(temperature_c=temperatures))
    assert (row.low_c, row.high_c) == (-5, 4.4)
    assert row.partial == []


def test_high_includes_the_published_daytime_high_of_that_date():
    row = one_day(
        grid(
            temperature_c=[("2026-12-22T07", "P1D", 4)],
            daytime_high_c=[
                ("2026-12-21T14", "PT13H", 20),
                ("2026-12-22T14", "PT13H", 5),
                ("2026-12-23T14", "PT13H", 30),
            ],
        )
    )
    assert (row.low_c, row.high_c) == (4, 5)
    assert row.partial == []


def test_amounts_are_shared_between_periods():
    # Noon is 19:00 UTC, one hour into the second block.
    rain = [("2026-12-22T12", "PT6H", 6), ("2026-12-22T18", "PT6H", 12)]
    row = one_day(grid(precip_mm=rain))
    assert row.morning.precip_mm == 8
    assert row.evening.precip_mm == 10
    assert row.morning.partial == ["precip_mm"]


def test_wind_direction_is_that_of_the_strongest_wind():
    row = one_day(
        grid(
            wind_kph=[("2026-12-22T07", "PT6H", 10), ("2026-12-22T13", "PT6H", 40)],
            wind_direction_deg=[
                ("2026-12-22T07", "PT5H", 90),
                ("2026-12-22T12", "PT7H", 270),
            ],
        )
    )
    assert row.morning.wind_kph == 40
    assert row.morning.wind_direction_deg == 270


def test_cloud_and_humidity_are_the_worst_of_the_period():
    sky = [("2026-12-22T07", "PT9H", 100), ("2026-12-22T16", "PT3H", 0)]
    damp = [("2026-12-22T07", "PT2H", 95), ("2026-12-22T09", "PT10H", 40)]
    morning = one_day(grid(sky_cover_pct=sky, humidity_pct=damp)).morning
    assert (morning.sky_cover_pct, morning.humidity_pct) == (100, 95)


def test_dates_beyond_the_forecast_are_empty():
    row = one_day(day=dt.date(2027, 1, 20))
    assert row.high_c is None and row.morning.wind_kph is None
    assert row.sources == {} and row.morning.sources == {}


def test_forecast_and_grid_are_reused_until_they_expire():
    now = [0.0]
    service = Service()
    forecasts = ExpiringCache(1800, clock=lambda: now[0])
    source = source_from(service, forecasts=forecasts)
    source.get_weather(*BOISE, DAY, 1)
    now[0] = 1799
    source.get_weather(*BOISE, DAY, 7)
    assert service.paths == ["/points/43.6135,-116.2035", "/gridpoints/BOI/133,86"]
    now[0] = 1800
    source.get_weather(*BOISE, DAY, 1)
    assert service.paths[2:] == ["/gridpoints/BOI/133,86"]


def test_places_abroad_are_outside_coverage_and_do_not_pause_the_service():
    service = Service()
    source = source_from(service)
    service.status = 404
    for _ in range(4):
        with pytest.raises(OutsideCoverageError):
            source.get_weather(34.5, 69.2, "Asia/Kabul", DAY, 1)
    service.status = 200
    assert source.get_weather(*BOISE, DAY, 1)


def test_service_is_left_alone_after_three_failures():
    service = Service()
    source = source_from(service)
    service.status = 500
    for _ in range(4):
        with pytest.raises(WeatherSourceError):
            source.get_weather(*BOISE, DAY, 1)
    assert len(service.paths) == 3


def test_unexpected_units_are_refused():
    changed = grid(wind_kph=[("2026-12-22T07", "PT6H", 10)])
    changed["properties"]["windSpeed"]["uom"] = "wmoUnit:m_s-1"
    with pytest.raises(WeatherSourceError, match="not understood"):
        one_day(changed)


@pytest.mark.parametrize(
    ("service_status", "time_zone", "expected"),
    [
        (200, "America/Boise", 200),
        (404, "America/Boise", 404),
        (500, "America/Boise", 503),
        (200, "Mars/Base", 422),
    ],
)
def test_api_status(monkeypatch, service_status, time_zone, expected):
    service = Service()
    service.status = service_status
    source = source_from(service)
    monkeypatch.setitem(app.dependency_overrides, weather_source, lambda: source)
    params = {"lat": 43.6, "lon": -116.2, "time_zone": time_zone, "start": "2026-12-22"}
    assert TestClient(app).get("/weather", params=params).status_code == expected
