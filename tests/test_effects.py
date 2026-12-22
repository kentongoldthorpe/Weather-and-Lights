import datetime as dt
from typing import Any

import pytest
from pydantic import ValidationError

from weather_light.adapters.thresholds import VARIABLE, load_thresholds
from weather_light.core.effects import HOUR, Level, WeatherRule, rate_period
from weather_light.core.models import WeatherHour, WeatherItem

START = dt.datetime(2026, 12, 22, 7, tzinfo=dt.UTC)
SYSTEMS = {system.name: system for system in load_thresholds().system}
GOOD = {
    "temperature_c": 15,
    "heat_index_c": 15,
    "wind_chill_c": 15,
    "sky_cover_pct": 0,
    "ceiling_m": None,
    "visibility_m": 16093,
    "wind_kph": 5,
    "gust_kph": 5,
    "humidity_pct": 40,
    "weather": [],
}


def hour(n=0, without=(), **values):
    fields: dict[str, Any] = {
        k: v for k, v in {**GOOD, **values}.items() if k not in without
    }
    return WeatherHour(
        start=START + n * HOUR, **fields, sources=dict.fromkeys(fields, "nws")
    )


def rate(name, *hours):
    return rate_period(SYSTEMS[name], hours)


def weather(kind, intensity=None, coverage="likely"):
    return [WeatherItem(kind=kind, intensity=intensity, coverage=coverage)]


@pytest.mark.parametrize("name", SYSTEMS)
def test_good_weather_is_green(name):
    assert rate(name, hour()).level == Level.GREEN


@pytest.mark.parametrize(
    ("name", "values", "level"),
    [
        ("Helicopter", {"ceiling_m": 304.8}, "green"),  # 1000 ft
        ("Helicopter", {"ceiling_m": 200}, "amber"),
        ("Helicopter", {"ceiling_m": 152.4}, "red"),  # 500 ft
        ("Helicopter", {"visibility_m": 3218.688}, "green"),  # 2 SM
        ("Helicopter", {"visibility_m": 804.672}, "red"),  # 1/2 SM
        ("Helicopter", {"wind_kph": 74}, "amber"),  # 40 kt, a gap in the manual
        ("Helicopter", {"gust_kph": 84}, "red"),  # 45 kt
        ("UAS", {"ceiling_m": 914.4}, "green"),  # 3000 ft
        ("UAS", {"ceiling_m": 900}, "red"),
        ("Personnel", {"heat_index_c": 29.4}, "amber"),  # 85 F
        ("Personnel", {"heat_index_c": 36}, "red"),  # 97 F
        ("Personnel", {"wind_chill_c": -33}, "red"),  # -27 F
        ("Night vision", {"ceiling_m": 600}, "amber"),
        ("Visual systems", {"visibility_m": 900}, "red"),
        ("Infrared sensors", {"humidity_pct": 86}, "red"),
        ("UAS", {"weather": weather("rain", "light")}, "amber"),
        ("UAS", {"weather": weather("rain", "heavy")}, "red"),
        ("Personnel", {"weather": weather("snow", "very_light")}, "green"),
        ("Personnel", {"weather": weather("rain")}, "amber"),  # intensity not given
        ("Helicopter", {"weather": weather("thunderstorms")}, "red"),
        ("Helicopter", {"weather": weather("volcanic_ash")}, "amber"),  # not listed
        (
            "Helicopter",
            {"weather": weather("thunderstorms", coverage="slight_chance")},
            "amber",
        ),
    ],
)
def test_thresholds(name, values, level):
    assert rate(name, hour(**values)).level == level


def test_period_is_rated_by_its_worst_hours():
    low = {"ceiling_m": 100}
    effect = rate("Helicopter", hour(0), hour(1, **low), hour(2, **low), hour(3))
    assert effect.level == Level.RED
    assert effect.codes == ["C"]
    assert effect.spans == [(START + HOUR, START + 3 * HOUR)]


def test_unknown_beats_good_but_not_bad():
    unknown = {"without": ("ceiling_m",)}
    effect = rate("Helicopter", hour(0), hour(1, **unknown))
    assert (effect.level, effect.codes) == (Level.UNKNOWN, ["C"])
    effect = rate("Helicopter", hour(0, wind_kph=100, **unknown))
    assert (effect.level, effect.missing) == (Level.RED, ["C"])


def test_hours_that_have_passed_are_ignored():
    past = WeatherHour(start=START)
    assert rate("Helicopter", past, hour(1)).level == Level.GREEN
    assert rate("Helicopter", past).level == Level.UNKNOWN
    after = WeatherHour(start=START + 2 * HOUR)
    assert rate("Helicopter", hour(1), after).level == Level.UNKNOWN


def test_misspelled_weather_is_refused():
    with pytest.raises(ValidationError, match="thunderstrom"):
        WeatherRule(red=["thunderstrom"])


def test_thresholds_can_be_replaced(tmp_path, monkeypatch):
    path = tmp_path / "unit.toml"
    path.write_text('source = "Unit SOP"\n[[system]]\nname = "Mortars"\n')
    monkeypatch.setenv(VARIABLE, str(path))
    assert load_thresholds().source == "Unit SOP"
