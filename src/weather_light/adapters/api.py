import datetime as dt
from typing import Annotated

from fastapi import Depends, FastAPI, Query

from weather_light.adapters.astral_light import AstralLightSource
from weather_light.core.models import LightDay
from weather_light.core.ports import LightSource

app = FastAPI(title="Weather and Light")


def light_source() -> LightSource:
    return AstralLightSource()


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
