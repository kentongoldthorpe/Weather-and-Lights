import datetime as dt
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from weather_light.adapters import ready, web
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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    with ready.keep_ready(ready.places(), light_source(), weather_source()):
        yield


app = FastAPI(title="Weather and Light", lifespan=lifespan)
app.add_middleware(GZipMiddleware)
app.include_router(web.router)
app.add_exception_handler(web.NotShown, web.not_shown)
app.mount("/static", web.StaticFilesToKeep(directory=web.FOLDER / "static"))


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
