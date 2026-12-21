import datetime as dt
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from weather_light.adapters.api import app
from weather_light.adapters.astral_light import AstralLightSource

LAT = 43.6135
LON = -116.2035
TIME_ZONE = "America/Boise"
USNO = Path(__file__).parent.parent / "examples" / "usno_oneday.json"


def boise_days(days: int):
    source = AstralLightSource()
    return source.get_light(LAT, LON, TIME_ZONE, dt.date(2026, 12, 20), days)


def usno_reference():
    """Naval Observatory values for Boise on 2026-12-20, converted to UTC."""
    data = json.loads(USNO.read_text())["properties"]["data"]
    zone = dt.timezone(dt.timedelta(hours=data["tz"]))
    day = dt.date(data["year"], data["month"], data["day"])

    def at(events, phen):
        text = next(e["time"] for e in events if e["phen"] == phen)
        return dt.datetime.combine(day, dt.time.fromisoformat(text), zone)

    return {
        "sunrise": at(data["sundata"], "Rise"),
        "sunset": at(data["sundata"], "Set"),
        "moonrise": at(data["moondata"], "Rise"),
        "moonset": at(data["moondata"], "Set"),
        "moon_illum_pct": int(data["fracillum"].rstrip("%")),
    }


def test_returns_one_row_per_day_in_order():
    rows = boise_days(3)
    assert [row.date for row in rows] == [
        dt.date(2026, 12, 20),
        dt.date(2026, 12, 21),
        dt.date(2026, 12, 22),
    ]


def test_sun_events_are_in_order():
    row = boise_days(1)[0]
    assert row.bmnt < row.sunrise < row.sunset < row.eent


def test_winter_day_is_shorter_than_twelve_hours():
    row = boise_days(1)[0]
    assert row.sunset - row.sunrise < dt.timedelta(hours=12)


def test_times_are_utc():
    row = boise_days(1)[0]
    assert row.sunrise.utcoffset() == dt.timedelta(0)


@pytest.mark.parametrize("field", ["sunrise", "sunset", "moonrise", "moonset"])
def test_times_match_naval_observatory(field):
    row = boise_days(1)[0]
    difference = abs(getattr(row, field) - usno_reference()[field])
    assert difference <= dt.timedelta(minutes=2)


def test_illumination_is_close_to_naval_observatory():
    row = boise_days(1)[0]
    assert abs(row.moon_illum_pct - usno_reference()["moon_illum_pct"]) <= 5


def test_api_returns_calculated_rows():
    params = {
        "lat": LAT,
        "lon": LON,
        "time_zone": TIME_ZONE,
        "start": "2026-12-20",
        "days": 2,
    }
    response = TestClient(app).get("/light", params=params)
    assert response.status_code == 200
    rows = response.json()
    assert [row["date"] for row in rows] == ["2026-12-20", "2026-12-21"]
    assert rows[0]["source"] == "calculated"


@pytest.mark.parametrize(
    ("field", "day", "expected"),
    [
        (
            "moonrise",
            dt.date(2026, 1, 3),
            dt.datetime(2026, 1, 4, 0, 41, tzinfo=dt.UTC),
        ),
        (
            "moonset",
            dt.date(2026, 1, 18),
            dt.datetime(2026, 1, 19, 0, 31, tzinfo=dt.UTC),
        ),
    ],
)
def test_moon_events_near_utc_midnight_are_found(field, day, expected):
    # Expected times come from PyEphem, not from astral.
    row = AstralLightSource().get_light(LAT, LON, TIME_ZONE, day, 1)[0]
    actual = getattr(row, field)
    assert actual is not None
    assert abs(actual - expected) <= dt.timedelta(minutes=2)


@pytest.mark.parametrize("field", ["moonrise", "moonset"])
def test_moon_events_are_missing_about_once_a_month(field):
    rows = AstralLightSource().get_light(
        LAT, LON, TIME_ZONE, dt.date(2026, 1, 1), days=365
    )
    assert 12 <= sum(getattr(row, field) is None for row in rows) <= 13


def test_moon_events_survive_astral_rounding_to_midnight():
    # At Fort Bliss the moon rises at 23:59:28 UTC, which crashes astral 3.2.
    row = AstralLightSource().get_light(
        31.8, -106.4, "America/Denver", dt.date(2025, 3, 12), 1
    )[0]
    expected_rise = dt.datetime(2025, 3, 12, 23, 59, tzinfo=dt.UTC)
    expected_set = dt.datetime(2025, 3, 12, 12, 36, tzinfo=dt.UTC)
    assert row.moonrise is not None and row.moonset is not None
    assert abs(row.moonrise - expected_rise) <= dt.timedelta(minutes=2)
    assert abs(row.moonset - expected_set) <= dt.timedelta(minutes=2)
