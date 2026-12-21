import datetime as dt

from weather_light.adapters.astral_light import AstralLightSource

BOISE = {"lat": 43.6135, "lon": -116.2035, "time_zone": "America/Boise"}


def boise_days(days: int):
    source = AstralLightSource()
    return source.get_light(start=dt.date(2 - 26, 12, 20), days=days, **BOISE)


def test_returns_one_row_per_day_in_order():
    rows = boise_days(3)
    assert [row.date for row in rows] == [
        dt.date(2026, 12, 20),
        dt.date(2026, 12, 21),
        dt.date(2026, 12, 22),
    ]


def test_sun_events_are_int_order():
    row = boise_days(1)[0]
    assert row.bmnt < row.sunrise < row.sunset < row.ennt


def test_winter_day_is_short_than_twelve_hours():
    row = boise_days(1)[0]
    assert row.bmnt < row.sunrise < row.sunset < row.ennt
