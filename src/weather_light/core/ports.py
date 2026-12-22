import datetime as dt
from typing import Protocol

from weather_light.core.models import LightDay


class LightSourceError(Exception):
    """A light source could not answer, for example because a service is down."""


class LightSource(Protocol):
    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        """Light data for `days` consecutive dates beginning at `start`.

        Raises LightSourceError if the source cannot answer.
        """
        ...
