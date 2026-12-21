import datetime as dt
from typing import Protocol

from weather_light.core.models import LightDay


class LightSource(Protocol):
    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        """Light data for `days` consecutive dates beginning at `start`."""
        ...
