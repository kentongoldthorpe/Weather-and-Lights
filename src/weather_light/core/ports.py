import datetime as dt
from typing import Protocol

from weather_light.core.models import LightDay, WeatherDay, WeatherHour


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


class WeatherSourceError(Exception):
    """A weather source could not answer, for example because a service is down."""


class OutsideCoverageError(WeatherSourceError):
    """A weather source has no forecasts for this place."""


class WeatherSource(Protocol):
    def get_weather(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[WeatherDay]:
        """Forecasts for `days` consecutive dates beginning at `start`.

        Dates beyond the forecast have rows without values. Raises
        OutsideCoverageError or WeatherSourceError if the source cannot answer.
        """
        ...

    def get_hours(
        self, lat: float, lon: float, time_zone: str, day: dt.date
    ) -> list[WeatherHour]:
        """Forecasts for each hour of a local date, with the same errors."""
        ...
