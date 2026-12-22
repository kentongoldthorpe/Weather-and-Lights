"""The inputs and data sources that the API and the web page share."""

from functools import cache
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Query
from pydantic import AfterValidator

from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.nws_weather import NwsWeatherSource
from weather_light.adapters.thresholds import load_thresholds
from weather_light.adapters.usno_light import UsnoLightSource
from weather_light.core.combined import CombinedLightSource
from weather_light.core.effects import Thresholds
from weather_light.core.ports import LightSource, WeatherSource


def _known_time_zone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (KeyError, OSError) as error:
        raise ValueError("unknown time zone") from error
    return name


Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]
TimeZone = Annotated[str, AfterValidator(_known_time_zone)]


@cache  # one instance, so that Naval Observatory answers are reused
def light_source() -> LightSource:
    """The Naval Observatory first, then calculated values for whatever is missing."""
    return CombinedLightSource([UsnoLightSource(), AstralLightSource()])


@cache  # one instance, so that forecasts are reused
def weather_source() -> WeatherSource:
    return NwsWeatherSource()


@cache
def thresholds() -> Thresholds:
    return load_thresholds()
