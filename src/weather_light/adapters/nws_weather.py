import datetime as dt
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from weather_light.adapters.circuit_breaker import CircuitBreaker
from weather_light.adapters.expiring_cache import ExpiringCache
from weather_light.core.models import WeatherDay, WeatherPeriod
from weather_light.core.ports import OutsideCoverageError, WeatherSourceError

URL = "https://api.weather.gov"
HEADERS = {"User-Agent": "weather-light"}  # the service refuses requests without one
TIMEOUT = 10  # seconds
FORECAST_SECONDS = 30 * 60  # new forecasts come out about hourly
GRID_SECONDS = 24 * 60 * 60  # which grid square a place is in rarely changes
HOUR = dt.timedelta(hours=1)

# Our fields, the service's names for them, and the units we rely on.
LAYERS = {
    "temperature_c": ("temperature", "wmoUnit:degC"),
    "daytime_high_c": ("maxTemperature", "wmoUnit:degC"),
    "sky_cover_pct": ("skyCover", "wmoUnit:percent"),
    "ceiling_m": ("ceilingHeight", "wmoUnit:m"),
    "visibility_m": ("visibility", "wmoUnit:m"),
    "wind_kph": ("windSpeed", "wmoUnit:km_h-1"),
    "wind_direction_deg": ("windDirection", "wmoUnit:degree_(angle)"),
    "gust_kph": ("windGust", "wmoUnit:km_h-1"),
    "precip_chance_pct": ("probabilityOfPrecipitation", "wmoUnit:percent"),
    "precip_mm": ("quantitativePrecipitation", "wmoUnit:mm"),
    "snow_mm": ("snowfallAmount", "wmoUnit:mm"),
    "humidity_pct": ("relativeHumidity", "wmoUnit:percent"),
    "weather": ("weather", None),
}


@dataclass(frozen=True)
class Block:
    """One forecast value and the time it is for."""

    start: dt.datetime
    end: dt.datetime
    value: Any

    def hours_within(self, start: dt.datetime, end: dt.datetime) -> float:
        overlap = min(self.end, end) - max(self.start, start)
        return max(overlap / HOUR, 0)

    @property
    def hours(self) -> float:
        return (self.end - self.start) / HOUR


@dataclass(frozen=True)
class Forecast:
    issued: dt.datetime
    layers: dict[str, list[Block]]


class NwsWeatherSource:
    """Forecasts for the United States from the National Weather Service."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        breaker: CircuitBreaker | None = None,
        forecasts: ExpiringCache[tuple[float, float], Forecast] | None = None,
    ):
        self.client = client or httpx.Client(
            headers=HEADERS, timeout=TIMEOUT, follow_redirects=True
        )
        self.breaker = breaker or CircuitBreaker()
        self._forecasts = forecasts or ExpiringCache(FORECAST_SECONDS)
        self._grids: ExpiringCache[tuple[float, float], str] = ExpiringCache(
            GRID_SECONDS
        )

    def get_weather(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[WeatherDay]:
        zone = ZoneInfo(time_zone)
        forecast = self._get_forecast(lat, lon)
        return [
            _weather_day(forecast, lat, lon, zone, start + dt.timedelta(days=offset))
            for offset in range(days)
        ]

    def _get_forecast(self, lat: float, lon: float) -> Forecast:
        place = (round(lat, 4), round(lon, 4))  # as precise as the service accepts
        forecast = self._forecasts.get(place)
        if forecast is not None:
            return forecast
        if not self.breaker.allow():
            raise WeatherSourceError(
                "National Weather Service is paused after repeated failures"
            )
        try:
            forecast = _parse(self._get_json(self._grid_url(place)))
        except OutsideCoverageError:
            self.breaker.succeeded()  # the service is up, and answered
            raise
        except httpx.HTTPError as error:
            self.breaker.failed()
            raise WeatherSourceError(
                f"National Weather Service request failed: {error}"
            ) from error
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            self.breaker.failed()
            raise WeatherSourceError(
                f"National Weather Service answer not understood: {error!r}"
            ) from error
        self.breaker.succeeded()
        self._forecasts.set(place, forecast)
        return forecast

    def _grid_url(self, place: tuple[float, float]) -> str:
        url = self._grids.get(place)
        if url is None:
            coords = ",".join(f"{n:.4f}".rstrip("0").rstrip(".") for n in place)
            try:
                url = self._get_json(f"{URL}/points/{coords}")["forecastGridData"]
            except httpx.HTTPStatusError as error:
                if error.response.status_code == httpx.codes.NOT_FOUND:
                    raise OutsideCoverageError(
                        "The National Weather Service only covers the United States"
                    ) from error
                raise
            if not url:
                raise ValueError("no forecast grid for this place")
            self._grids.set(place, url)
        return url

    def _get_json(self, url: str) -> dict[str, Any]:
        response = self.client.get(url)
        response.raise_for_status()
        return response.json()["properties"]


def _parse(properties: dict[str, Any]) -> Forecast:
    layers = {}
    for field, (name, unit) in LAYERS.items():
        layer = properties.get(name, {})
        blocks = [_block(entry) for entry in layer.get("values", [])]
        if blocks and unit is not None and layer["uom"] != unit:
            raise ValueError(f"{name} is in {layer['uom']}, not {unit}")
        layers[field] = [block for block in blocks if block.value is not None]
    return Forecast(dt.datetime.fromisoformat(properties["updateTime"]), layers)


def _block(entry: dict[str, Any]) -> Block:
    """Reads times such as 2026-12-21T17:00:00+00:00/P1DT3H."""
    start_text, duration = entry["validTime"].split("/")
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", duration)
    if match is None:
        raise ValueError(f"unknown duration {duration}")
    days, hours, minutes = (int(number or 0) for number in match.groups())
    start = dt.datetime.fromisoformat(start_text)
    length = dt.timedelta(days=days, hours=hours, minutes=minutes)
    return Block(start, start + length, entry["value"])


def _weather_day(
    forecast: Forecast, lat: float, lon: float, zone: ZoneInfo, day: dt.date
) -> WeatherDay:
    def local(date: dt.date, hour: int) -> dt.datetime:
        return dt.datetime.combine(date, dt.time(hour), zone).astimezone(dt.UTC)

    midnight, noon = local(day, 0), local(day, 12)
    next_midnight = local(day + dt.timedelta(days=1), 0)
    summary = _Summary(forecast, midnight, next_midnight)

    def high(hourly: list[Block]) -> float:
        # The peak can fall between the hourly values, so include the published daytime
        # high. The published low is for a night, which is part of two dates.
        daytime = [
            block
            for block in forecast.layers["daytime_high_c"]
            if midnight <= block.start and block.end <= next_midnight
        ]
        return _highest(hourly + daytime)

    return WeatherDay(
        date=day,
        lat=lat,
        lon=lon,
        issued=forecast.issued,
        high_c=summary.get("high_c", high, layer="temperature_c", digits=1),
        low_c=summary.get("low_c", _lowest, layer="temperature_c", digits=1),
        morning=_weather_period(forecast, midnight, noon),
        evening=_weather_period(forecast, noon, next_midnight),
        sources=summary.sources,
        partial=summary.partial,
    )


def _weather_period(
    forecast: Forecast, start: dt.datetime, end: dt.datetime
) -> WeatherPeriod:
    summary = _Summary(forecast, start, end)

    def wind_direction(directions: list[Block]) -> float | None:
        winds = summary.blocks("wind_kph")
        if not winds:
            return None
        strongest = max(winds, key=lambda block: block.value)
        when = max(strongest.start, start)
        return next((b.value for b in directions if b.start <= when < b.end), None)

    def total(blocks: list[Block]) -> float:
        # Amounts are for a whole block, so take the share that is in this period.
        return sum(b.value * b.hours_within(start, end) / b.hours for b in blocks)

    def average(blocks: list[Block]) -> float:
        hours = [block.hours_within(start, end) for block in blocks]
        values = [block.value for block in blocks]
        return sum(v * h for v, h in zip(values, hours, strict=True)) / sum(hours)

    return WeatherPeriod(
        start=start,
        end=end,
        weather=summary.get("weather", _descriptions),
        sky_cover_pct=summary.get("sky_cover_pct", average),
        ceiling_m=summary.get("ceiling_m", _lowest_ceiling),
        visibility_m=summary.get("visibility_m", _lowest),
        wind_kph=summary.get("wind_kph", _highest),
        wind_direction_deg=summary.get("wind_direction_deg", wind_direction),
        gust_kph=summary.get("gust_kph", _highest),
        precip_chance_pct=summary.get("precip_chance_pct", _highest),
        precip_mm=summary.get("precip_mm", total, digits=1),
        snow_mm=summary.get("snow_mm", total, digits=1),
        humidity_pct=summary.get("humidity_pct", average),
        sources=summary.sources,
        partial=summary.partial,
    )


class _Summary:
    """Reduces forecast blocks to one value per field, noting what was covered."""

    def __init__(self, forecast: Forecast, start: dt.datetime, end: dt.datetime):
        self.forecast, self.start, self.end = forecast, start, end
        self.sources: dict[str, str] = {}
        self.partial: list[str] = []

    def blocks(self, layer: str) -> list[Block]:
        return [
            block
            for block in self.forecast.layers[layer]
            if block.hours_within(self.start, self.end) > 0
        ]

    def get(
        self,
        field: str,
        reduce: Callable[[list[Block]], Any],
        layer: str | None = None,
        digits: int | None = None,
    ) -> Any:
        blocks = self.blocks(layer or field)
        if not blocks:
            return None
        self.sources[field] = "nws"
        covered = sum(block.hours_within(self.start, self.end) for block in blocks)
        if covered < (self.end - self.start) / HOUR:
            self.partial.append(field)
        value = reduce(blocks)
        return round(value, digits) if isinstance(value, int | float) else value


def _highest(blocks: list[Block]) -> float:
    return max(block.value for block in blocks)


def _lowest(blocks: list[Block]) -> float:
    return min(block.value for block in blocks)


def _lowest_ceiling(blocks: list[Block]) -> float | None:
    # The service gives -30.48 m (-100 ft) in hours without a ceiling. That is not in
    # its documentation, but it is only seen when less than most of the sky is covered.
    return min((block.value for block in blocks if block.value >= 0), default=None)


def _descriptions(blocks: list[Block]) -> list[str]:
    """Each kind of weather once, in the order they come. Empty if there is none."""
    found = []
    for block in blocks:
        for item in block.value:
            if item["weather"] is None:
                continue
            words = (item["coverage"], item["intensity"], item["weather"])
            text = " ".join(word for word in words if word).replace("_", " ")
            if text not in found:
                found.append(text)
    return found
