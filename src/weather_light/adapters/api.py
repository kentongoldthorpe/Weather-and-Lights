import datetime as dt
from functools import cache
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import AfterValidator

from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.charts import Place, light_page, weather_page
from weather_light.adapters.nws_weather import NwsWeatherSource
from weather_light.adapters.thresholds import load_thresholds
from weather_light.adapters.usno_light import UsnoLightSource
from weather_light.core.combined import CombinedLightSource
from weather_light.core.effects import Thresholds
from weather_light.core.models import LightDay, WeatherDay
from weather_light.core.ports import (
    LightSource,
    OutsideCoverageError,
    WeatherSource,
    WeatherSourceError,
)
from weather_light.core.timeline import MARGIN, nights

app = FastAPI(title="Weather and Light")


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


@app.exception_handler(WeatherSourceError)
def weather_error(request: Request, error: WeatherSourceError) -> JSONResponse:
    status = 404 if isinstance(error, OutsideCoverageError) else 503
    return JSONResponse({"detail": str(error)}, status)


@app.get("/light")
def get_light(
    lat: Latitude,
    lon: Longitude,
    time_zone: TimeZone,
    start: dt.date,
    source: Annotated[LightSource, Depends(light_source)],
    days: Annotated[int, Query(ge=1, le=14)] = 1,
) -> list[LightDay]:
    return source.get_light(lat, lon, time_zone, start, days)


@app.get("/weather")
def get_weather(
    lat: Latitude,
    lon: Longitude,
    time_zone: TimeZone,
    start: dt.date,
    source: Annotated[WeatherSource, Depends(weather_source)],
    days: Annotated[int, Query(ge=1, le=7)] = 1,
) -> list[WeatherDay]:
    return source.get_weather(lat, lon, time_zone, start, days)


@app.get("/chart/light", response_class=HTMLResponse)
def light_chart(
    lat: Latitude,
    lon: Longitude,
    time_zone: TimeZone,
    start: dt.date,
    source: Annotated[LightSource, Depends(light_source)],
    days: Annotated[int, Query(ge=1, le=14)] = 5,
) -> str:
    """Sunlight, twilight and moonlight for each night, from noon to noon."""
    # A night ends on the next date, and the chart needs the days around it.
    first, count = start - dt.timedelta(days=MARGIN), days + 1 + 2 * MARGIN
    rows = source.get_light(lat, lon, time_zone, first, count)
    place = Place(lat, lon, time_zone)
    return light_page(place, nights(rows, place.zone), rows)


@app.get("/chart/weather", response_class=HTMLResponse)
def weather_chart(
    lat: Latitude,
    lon: Longitude,
    time_zone: TimeZone,
    start: dt.date,
    source: Annotated[WeatherSource, Depends(weather_source)],
    light: Annotated[LightSource, Depends(light_source)],
    limits: Annotated[Thresholds, Depends(thresholds)],
    days: Annotated[int, Query(ge=1, le=7)] = 5,
) -> str:
    """The forecast by half day, and its effects on operations."""
    forecast = source.get_weather(lat, lon, time_zone, start, days)
    hours = [source.get_hours(lat, lon, time_zone, day.date) for day in forecast]
    rows = light.get_light(lat, lon, time_zone, start, days)
    return weather_page(Place(lat, lon, time_zone), forecast, hours, rows, limits)
