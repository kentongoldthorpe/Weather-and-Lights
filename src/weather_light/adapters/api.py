import datetime as dt
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from weather_light.adapters import web
from weather_light.adapters.sources import (
    Latitude,
    Longitude,
    TimeZone,
    light_source,
    weather_source,
)
from weather_light.core.models import LightDay, WeatherDay
from weather_light.core.ports import (
    LightSource,
    OutsideCoverageError,
    WeatherSource,
    WeatherSourceError,
)

app = FastAPI(title="Weather and Light")
app.include_router(web.router)
app.mount("/static", StaticFiles(directory=web.FOLDER / "static"), name="static")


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
