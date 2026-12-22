import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from math import inf
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from weather_light.core.models import WeatherHour, WeatherItem

HOUR = dt.timedelta(hours=1)

PRECIPITATION = {
    "drizzle",
    "hail",
    "ice_crystals",
    "rain",
    "rain_showers",
    "sleet",
    "snow",
    "snow_showers",
}
# Words for thresholds, besides light, moderate and heavy precipitation.
KIND_TERMS = {
    "snow": "snow",
    "snow_showers": "snow",
    "freezing_rain": "freezing rain",
    "freezing_drizzle": "freezing drizzle",
    "thunderstorms": "thunderstorms",
    "fog": "fog",
    "freezing_fog": "fog",
    "ice_fog": "fog",
    "blowing_sand": "blowing sand",
    "blowing_dust": "blowing sand",
}
TERMS = {
    *KIND_TERMS.values(),
    "light precipitation",
    "moderate precipitation",
    "heavy precipitation",
}
# What the chart prints beside a rating caused by weather. Others are P.
TERM_CODES = {"thunderstorms": "TS", "fog": "V", "blowing sand": "V"}
UNLIKELY = {"slight_chance", "isolated"}  # under about 25 percent


class Level(StrEnum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"
    UNKNOWN = "unknown"


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    at_least: float | None = None
    above: float | None = None
    at_most: float | None = None
    below: float | None = None

    def checks(self, value: float) -> list[bool]:
        checks = []
        if self.at_least is not None:
            checks.append(value >= self.at_least)
        if self.above is not None:
            checks.append(value > self.above)
        if self.at_most is not None:
            checks.append(value <= self.at_most)
        if self.below is not None:
            checks.append(value < self.below)
        return checks


class NumberRule(BaseModel):
    """Red if any red limit is met, green if all green ones are, otherwise amber."""

    model_config = ConfigDict(extra="forbid")

    field: Literal[
        "ceiling_ft",
        "visibility_sm",
        "wind_kt",
        "temperature_f",
        "heat_index_f",
        "wind_chill_f",
        "humidity_pct",
        "sky_cover_pct",
    ]
    code: str
    green: Limits
    red: Limits = Limits()

    def rate(self, hour: WeatherHour) -> Level:
        value = _value(self.field, hour)
        if value is None:
            return Level.UNKNOWN
        if any(self.red.checks(value)):
            return Level.RED
        return Level.GREEN if all(self.green.checks(value)) else Level.AMBER


class WeatherRule(BaseModel):
    """Weather that is not listed is amber, so that nothing is passed over."""

    model_config = ConfigDict(extra="forbid")

    green: list[str] = []
    amber: list[str] = []
    red: list[str] = []

    @field_validator("green", "amber", "red")
    @classmethod
    def _known(cls, terms: list[str]) -> list[str]:
        unknown = set(terms) - TERMS
        if unknown:
            raise ValueError(f"unknown weather {sorted(unknown)}, use {sorted(TERMS)}")
        return terms

    def rate(self, item: WeatherItem) -> tuple[str, Level]:
        terms = _terms(item)
        code = next((TERM_CODES[term] for term in terms if term in TERM_CODES), "P")
        if any(term in self.red for term in terms):
            unlikely = item.coverage in UNLIKELY
            return code, Level.AMBER if unlikely else Level.RED
        if any(term in self.amber for term in terms):
            return code, Level.AMBER
        if any(term in self.green for term in terms):
            return code, Level.GREEN
        return code, Level.AMBER


class System(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    not_assessed: list[str] = []
    weather: WeatherRule | None = None
    limits: list[NumberRule] = []

    def rate(self, hour: WeatherHour) -> list[tuple[str, Level]]:
        """A reason code and level for each thing that matters to this system."""
        ratings = [(rule.code, rule.rate(hour)) for rule in self.limits]
        if self.weather is not None:
            if hour.weather is None:
                ratings.append(("P", Level.UNKNOWN))
            else:
                ratings += [self.weather.rate(item) for item in hour.weather]
        return ratings


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str
    system: list[System] = Field(min_length=1)


@dataclass(frozen=True)
class Effect:
    """A system's rating for a period, which is that of its worst hour."""

    level: Level
    codes: list[str]  # what caused the level, or for UNKNOWN what is missing
    spans: list[tuple[dt.datetime, dt.datetime]]  # when it is at that level
    missing: list[str]  # codes without a forecast for some of the time


def rate_period(system: System, hours: Iterable[WeatherHour]) -> Effect:
    """Rate a period, in which known bad beats unknown, and unknown beats good."""
    rated = [(hour.start, system.rate(hour)) for hour in without_past(hours)]
    levels = {level for _, ratings in rated for _, level in ratings}
    order = (Level.RED, Level.AMBER, Level.UNKNOWN)
    level = next((level for level in order if level in levels), Level.GREEN)
    if level == Level.GREEN:
        return Effect(level, [], [], [])
    codes: list[str] = []
    spans: list[tuple[dt.datetime, dt.datetime]] = []
    for start, ratings in rated:
        causes = [code for code, found in ratings if found == level]
        codes += [code for code in dict.fromkeys(causes) if code not in codes]
        if not causes:
            continue
        if spans and spans[-1][1] == start:
            spans[-1] = (spans[-1][0], start + HOUR)
        else:
            spans.append((start, start + HOUR))
    missing = [c for _, found in rated for c, lev in found if lev == Level.UNKNOWN]
    return Effect(level, codes, spans, list(dict.fromkeys(missing)))


def without_past(hours: Iterable[WeatherHour]) -> list[WeatherHour]:
    """Hours from where the forecast starts, or all of them if none has a forecast.

    Forecasts leave out hours that have passed, which says nothing about the rest.
    """
    hours = list(hours)
    first = next((n for n, hour in enumerate(hours) if hour.sources), 0)
    return hours[first:]


def _terms(item: WeatherItem) -> list[str]:
    terms = [KIND_TERMS[item.kind]] if item.kind in KIND_TERMS else []
    if item.kind in PRECIPITATION:
        # Without a stated intensity, assume the middle one.
        intensity = (item.intensity or "moderate").removeprefix("very_")
        terms.append(f"{intensity} precipitation")
    return terms


def _value(field: str, hour: WeatherHour) -> float | None:
    """A forecast value in the units thresholds are published in."""

    def fahrenheit(celsius: float | None) -> float | None:
        return None if celsius is None else round(celsius * 1.8 + 32)

    match field:
        case "ceiling_ft":
            if "ceiling_m" not in hour.sources:
                return None
            return inf if hour.ceiling_m is None else round(hour.ceiling_m / 0.3048)
        case "visibility_sm":
            metres = hour.visibility_m
            return None if metres is None else round(metres / 1609.344, 2)
        case "wind_kt":  # the stronger of sustained wind and gusts
            if hour.wind_kph is None:
                return None
            return round(max(hour.wind_kph, hour.gust_kph or 0) / 1.852)
        case "temperature_f":
            return fahrenheit(hour.temperature_c)
        case "heat_index_f":
            return fahrenheit(hour.heat_index_c)
        case "wind_chill_f":
            return fahrenheit(hour.wind_chill_c)
        case "humidity_pct":
            return hour.humidity_pct
        case "sky_cover_pct":
            return hour.sky_cover_pct
    raise ValueError(f"unknown field {field}")
