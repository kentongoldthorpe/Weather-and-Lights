"""Keeps data ready for the places a server is used for most.

Without this, the first person to ask about a place waits for the National Weather
Service and the Naval Observatory. Off unless places are named in the environment.
"""

import datetime as dt
import logging
import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter, ValidationError

from weather_light.adapters.nws_weather import FORECAST_SECONDS, NwsWeatherSource
from weather_light.adapters.sources import Latitude, Longitude, TimeZone
from weather_light.adapters.web import MAX_DAYS
from weather_light.core.ports import LightSource, LightSourceError, WeatherSourceError
from weather_light.core.timeline import MARGIN

VARIABLE = "WEATHER_LIGHT_PLACES"
EVERY = FORECAST_SECONDS * 2 / 3  # seconds, to be done before a forecast expires

type ReadyPlace = tuple[float, float, str]

_checked = TypeAdapter(tuple[Latitude, Longitude, TimeZone])
log = logging.getLogger(__name__)


def places(text: str | None = None) -> list[ReadyPlace]:
    """From text such as "43.6135,-116.2035,America/Boise; 25.79,-80.29,UTC"."""
    text = os.environ.get(VARIABLE, "") if text is None else text
    found = []
    for item in filter(None, (part.strip() for part in text.split(";"))):
        try:
            found.append(
                _checked.validate_python(tuple(n.strip() for n in item.split(",")))
            )
        except ValidationError as error:
            raise ValueError(
                f"{VARIABLE}: {item!r} is not latitude,longitude,time zone"
            ) from error
    return found


def get_ready(
    wanted: list[ReadyPlace], light: LightSource, weather: NwsWeatherSource
) -> None:
    """One place at a time, to go easy on public services."""
    for lat, lon, time_zone in wanted:
        today = dt.datetime.now(ZoneInfo(time_zone)).date()
        first = today - dt.timedelta(days=MARGIN)
        try:
            weather.refresh(lat, lon)
        except WeatherSourceError as error:
            log.warning("No forecast ready for %s, %s: %s", lat, lon, error)
        try:
            light.get_light(lat, lon, time_zone, first, MAX_DAYS + 1 + 2 * MARGIN)
        except LightSourceError as error:
            log.warning("No light data ready for %s, %s: %s", lat, lon, error)


@contextmanager
def keep_ready(
    wanted: list[ReadyPlace],
    light: LightSource,
    weather: NwsWeatherSource,
    every: float = EVERY,
) -> Generator[None]:
    """Does it now and then regularly, in the background, until the block ends."""
    if not wanted:
        yield
        return
    stop = threading.Event()

    def repeat() -> None:
        while not stop.is_set():
            try:
                get_ready(wanted, light, weather)
            except Exception:  # so that one surprise does not end it for good
                log.exception("Could not get data ready")
            stop.wait(every)

    threading.Thread(target=repeat, name="keep-ready", daemon=True).start()
    try:
        yield
    finally:
        stop.set()
