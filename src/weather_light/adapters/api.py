import datetime as dt
from functools import cache
from typing import Annotated

from fastapi import Depends, FastAPI, Query

from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.usno_light import UsnoLightSource
from weather_light.core.combined import CombinedLightSource
from weather_light.core.models import LightDay
from weather_light.core.ports import LightSource

app = FastAPI(title="Weather and Light")


@cache  # one instance, so that Naval Observatory answers are reused
def light_source() -> LightSource:
    """The Naval Observatory first, then calculated values for whatever is missing."""
    return CombinedLightSource([UsnoLightSource(), AstralLightSource()])


@app.get("/light")
def get_light(
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    time_zone: str,
    start: dt.date,
    source: Annotated[LightSource, Depends(light_source)],
    days: Annotated[int, Query(ge=1, le=14)] = 1,
) -> list[LightDay]:
    return source.get_light(lat, lon, time_zone, start, days)
