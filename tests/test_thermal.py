import datetime as dt
import math
from zoneinfo import ZoneInfo

import pytest
from astral import Observer
from astral.sun import elevation, noon

from weather_light.core import thermal
from weather_light.core.thermal import Conditions, Ground, Steel, crossover_days

BEIJING = (39.98, 116.34, "Asia/Shanghai")
BOISE = (43.6, -116.2, "America/Boise")
ARCTIC = (71.29, -156.79, "America/Anchorage")


def weather(place, day, low, high, cloud=0, hours=49):
    """Steady wind and cloud, coldest at 0300 and warmest at 1500."""
    lat, lon, zone = place[0], place[1], ZoneInfo(place[2])
    start = dt.datetime.combine(day, dt.time(), zone).astimezone(dt.UTC)
    found = []
    for n in range(hours):
        when = start + dt.timedelta(hours=n)
        part = math.cos(2 * math.pi * (when.astimezone(zone).hour - 3) / 24)
        air = (low + high) / 2 - (high - low) / 2 * part
        height = elevation(Observer(lat, lon), when, with_refraction=False)
        found.append(Conditions(when, height, air, 40, 8, cloud))
    return found


def estimate(place, day, hours):
    middle = noon(Observer(*place[:2]), day, ZoneInfo(place[2]))
    return crossover_days(hours, [middle])[0]


def test_near_the_times_seen_in_beijing():
    # Steel sheets against a concrete road had almost no contrast at 0650 and 1805.
    # https://www.mdpi.com/1424-8220/17/1/56. The weather here is assumed.
    steps = thermal._steps(weather(BEIJING, dt.date(2016, 3, 15), 2, 15, hours=25))
    steel = thermal._steel(Steel("sheet", 0.002), steps)
    road = thermal._ground(Ground("concrete", 1.4, 2.0e6, 0.65, 0.0), steps)
    morning, evening = thermal._compare(steps, steel, road)
    assert morning.target_warming and not evening.target_warming
    zone = ZoneInfo(BEIJING[2])
    for crossing, clock in ((morning, (6, 50)), (evening, (18, 5))):
        seen = dt.datetime(2016, 3, 15, *clock, tzinfo=zone)
        assert abs(crossing.time - seen) <= dt.timedelta(hours=1)


@pytest.mark.parametrize(("month", "low", "high"), [(7, 16, 34), (12, -6, 3)])
def test_clear_days_have_a_morning_and_an_evening_window(month, low, high):
    day = dt.date(2026, month, 22)
    found = estimate(BOISE, day, weather(BOISE, day, low, high))
    middle = noon(Observer(*BOISE[:2]), day, ZoneInfo(BOISE[2]))
    assert found.morning and found.evening
    assert found.morning.end < middle < found.evening.start
    assert found.morning.always and found.evening.always


def test_time_without_a_forecast_is_not_known():
    day = dt.date(2026, 7, 22)
    late = weather(BOISE, day, 16, 34)[15:]
    found = estimate(BOISE, day, late)
    assert found.morning is None and not found.morning_known
    assert found.evening and found.evening.partial


def test_not_estimated_without_sunrise():
    day = dt.date(2026, 12, 22)
    found = estimate(ARCTIC, day, weather(ARCTIC, day, -25, -20))
    assert not found.morning_known and not found.evening_known


def test_surfaces_settle_at_air_temperature_without_sun_or_sky_loss():
    start = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    air = 283.15
    sky = thermal.STEFAN_BOLTZMANN * air**4
    steps = [
        thermal._Step(start + n * thermal.STEP, 0, sky, air, 1.0, 10)
        for n in range(720)
    ]
    dry = thermal.BACKGROUNDS[0]
    for temperatures in (
        thermal._steel(thermal.TARGETS[0], steps),
        thermal._ground(dry, steps),
    ):
        assert abs(temperatures[-1] - air) < 0.01
