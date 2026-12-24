import datetime as dt
import re
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from weather_light.adapters.circuit_breaker import CircuitBreaker
from weather_light.adapters.expiring_cache import ExpiringCache
from weather_light.core.feels_like import NO_HEAT_INDEX_BELOW, NO_WIND_CHILL_ABOVE
from weather_light.core.half_days import day_times, summarize_day
from weather_light.core.models import WeatherDay, WeatherHour, WeatherItem
from weather_light.core.ports import OutsideCoverageError, WeatherSourceError

URL = "https://api.weather.gov"
HEADERS = {"User-Agent": "weather-light"}  # the service refuses requests without one
TIMEOUT = 10  # seconds
FORECAST_SECONDS = 30 * 60  # new forecasts come out about hourly
GRID_SECONDS = 24 * 60 * 60  # which grid square a place is in rarely changes
HOUR = dt.timedelta(hours=1)
AMOUNTS = {"precip_mm", "snow_mm"}

# Our fields, the service's names for them, and the units we rely on.
LAYERS = {
    "temperature_c": ("temperature", "wmoUnit:degC"),
    "heat_index_c": ("heatIndex", "wmoUnit:degC"),
    "wind_chill_c": ("windChill", "wmoUnit:degC"),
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
        found = []
        for day in (start + dt.timedelta(days=offset) for offset in range(days)):
            midnight, _, next_midnight = day_times(day, zone)
            hours = _weather_hours(forecast, midnight, next_midnight)
            high = _published_high(forecast, midnight, next_midnight)
            found.append(
                summarize_day(day, lat, lon, zone, hours, forecast.issued, high)
            )
        return found

    def get_hours(
        self, lat: float, lon: float, time_zone: str, day: dt.date
    ) -> list[WeatherHour]:
        forecast = self._get_forecast(lat, lon)
        midnight, _, next_midnight = day_times(day, ZoneInfo(time_zone))
        return _weather_hours(forecast, midnight, next_midnight)

    def _get_forecast(self, lat: float, lon: float) -> Forecast:
        place = (round(lat, 4), round(lon, 4))  # as precise as the service accepts
        forecast = self._forecasts.get(place)
        return forecast or self._ask(place)

    def refresh(self, lat: float, lon: float) -> None:
        """Gets a new forecast early. If that fails, the one before is still used."""
        self._ask((round(lat, 4), round(lon, 4)))

    def _ask(self, place: tuple[float, float]) -> Forecast:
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


def _weather_hours(
    forecast: Forecast, start: dt.datetime, end: dt.datetime
) -> list[WeatherHour]:
    count = round((end - start) / HOUR)
    return [_weather_hour(forecast, start + n * HOUR) for n in range(count)]


def _weather_hour(forecast: Forecast, hour: dt.datetime) -> WeatherHour:
    values = {}
    for field in WeatherHour.model_fields.keys() & LAYERS.keys():
        for block in forecast.layers[field]:
            if field in AMOUNTS:
                # Amounts are for a whole block, so take the share in this hour.
                share = block.hours_within(hour, hour + HOUR) / block.hours
                if share:
                    values[field] = values.get(field, 0) + block.value * share
            elif block.start <= hour < block.end:
                values[field] = block.value
    if "temperature_c" in values:
        temperature = values["temperature_c"]
        if temperature < NO_HEAT_INDEX_BELOW:
            values.setdefault("heat_index_c", temperature)
        if temperature > NO_WIND_CHILL_ABOVE:
            values.setdefault("wind_chill_c", temperature)
    sources = dict.fromkeys(values, "nws")
    if "ceiling_m" in values:
        values["ceiling_m"] = _ceiling(values["ceiling_m"])
    if "weather" in values:
        values["weather"] = _weather_items(values["weather"])
    return WeatherHour(start=hour, **values, sources=sources)


def _published_high(
    forecast: Forecast, start: dt.datetime, end: dt.datetime
) -> float | None:
    # The published low is for a night, which is part of two dates, so it is not used.
    blocks = forecast.layers["daytime_high_c"]
    found = [b.value for b in blocks if start <= b.start and b.end <= end]
    return max(found, default=None)


def _ceiling(value: float) -> float | None:
    # The service gives -30.48 m (-100 ft) in hours without a ceiling. That is not in
    # its documentation, but it is only seen when less than most of the sky is covered.
    return value if value >= 0 else None


def _weather_items(value: list[dict[str, Any]]) -> list[WeatherItem]:
    return [
        WeatherItem(
            kind=item["weather"],
            intensity=item["intensity"],
            coverage=item["coverage"],
        )
        for item in value
        if item["weather"] is not None
    ]
