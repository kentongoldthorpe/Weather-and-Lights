"""Half days from hours, values set by hand, and what to rate when there are no hours.

Detail goes one way: hours become half days, and half days are never made into hours.
A half day keeps its worst hour, so it never looks better than the weather it is from.
"""

import datetime as dt
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from weather_light.core.effects import Effect, System, rate_period, without_past
from weather_light.core.feels_like import (
    dew_point,
    heat_index,
    humidity_at,
    wind_chill,
)
from weather_light.core.models import (
    WeatherDay,
    WeatherHour,
    WeatherItem,
    WeatherPeriod,
)

HOUR = dt.timedelta(hours=1)
EDITED = "edited"  # by hand, in place of a value the source had
TYPED = "typed"  # by hand, where there was no value
BY_HAND = {EDITED, TYPED}

# For each value of a half day: which values of the hours it is from, how, and the
# digits kept.
SUMMARIES: dict[str, tuple[str, Callable[[list[Any]], Any], int | None]] = {
    "temp_max_c": ("temperature_c", max, 1),
    "temp_min_c": ("temperature_c", min, 1),
    "sky_cover_pct": ("sky_cover_pct", max, None),
    "visibility_m": ("visibility_m", min, None),
    "wind_kph": ("wind_kph", max, None),
    "gust_kph": ("gust_kph", max, None),
    "precip_chance_pct": ("precip_chance_pct", max, None),
    "precip_mm": ("precip_mm", sum, 1),
    "snow_mm": ("snow_mm", sum, 1),
    "humidity_pct": ("humidity_pct", max, None),
}
# Values that mean the same for an hour and a half day, and that ratings use.
SHARED = (
    "sky_cover_pct",
    "ceiling_m",
    "visibility_m",
    "wind_kph",
    "gust_kph",
    "humidity_pct",
)


def day_times(day: dt.date, zone: ZoneInfo) -> tuple[dt.datetime, ...]:
    """Local midnight, noon and the next midnight, in UTC."""
    clocks = ((day, 0), (day, 12), (day + dt.timedelta(days=1), 0))
    return tuple(
        dt.datetime.combine(date, dt.time(hour), zone).astimezone(dt.UTC)
        for date, hour in clocks
    )


def summarize_day(
    day: dt.date,
    lat: float,
    lon: float,
    zone: ZoneInfo,
    hours: Sequence[WeatherHour],
    issued: dt.datetime | None,
    published_high: float | None = None,
) -> WeatherDay:
    """`published_high` is for a peak that falls between the hourly values."""
    midnight, noon, next_midnight = day_times(day, zone)
    halves = [
        _summarize([h for h in hours if start <= h.start < end], start, end)
        for start, end in ((midnight, noon), (noon, next_midnight))
    ]
    known = [half for half in halves if half.temp_max_c is not None]
    if known and published_high is not None:
        warmest = max(known, key=lambda half: half.temp_max_c or 0)
        if published_high > (warmest.temp_max_c or 0):
            warmest.temp_max_c = round(published_high, 1)
    return make_day(day, lat, lon, issued, halves[0], halves[1])


def make_day(
    day: dt.date,
    lat: float,
    lon: float,
    issued: dt.datetime | None,
    morning: WeatherPeriod,
    evening: WeatherPeriod,
) -> WeatherDay:
    values: dict[str, float | None] = {}
    sources: dict[str, str] = {}
    partial = []
    for field, part, worst in (
        ("high_c", "temp_max_c", max),
        ("low_c", "temp_min_c", min),
    ):
        halves = [h for h in (morning, evening) if getattr(h, part) is not None]
        values[field] = None
        if not halves:
            continue
        chosen = worst(halves, key=lambda half: getattr(half, part))
        values[field] = getattr(chosen, part)
        found = [half.sources[part] for half in halves]
        sources[field] = EDITED if EDITED in found else chosen.sources[part]
        if len(halves) < 2 or any(part in half.partial for half in halves):
            partial.append(field)
    return WeatherDay(
        date=day,
        lat=lat,
        lon=lon,
        issued=issued,
        high_c=values["high_c"],
        low_c=values["low_c"],
        morning=morning,
        evening=evening,
        sources=sources,
        partial=partial,
    )


def _summarize(
    hours: list[WeatherHour], start: dt.datetime, end: dt.datetime
) -> WeatherPeriod:
    values: dict[str, Any] = {}
    sources: dict[str, str] = {}
    partial = []

    def known(field: str, name: str) -> list[WeatherHour]:
        """The hours that have a value, noting for `name` how many there are."""
        found = [hour for hour in hours if field in hour.sources]
        if found:
            sources[name] = found[0].sources[field]
            if len(found) < len(hours):
                partial.append(name)
        return found

    for name, (field, reduce, digits) in SUMMARIES.items():
        if found := known(field, name):
            values[name] = round(reduce([getattr(h, field) for h in found]), digits)
    if found := known("ceiling_m", "ceiling_m"):
        ceilings = [h.ceiling_m for h in found if h.ceiling_m is not None]
        # Whole meters would turn 3000 ft, which is a limit, into 2999.
        values["ceiling_m"] = round(min(ceilings), 1) if ceilings else None
    if found := known("weather", "weather"):
        texts = [item.text for hour in found for item in hour.weather or []]
        values["weather"] = list(dict.fromkeys(texts))
    winds = [hour for hour in hours if hour.wind_kph is not None]
    if winds and known("wind_direction_deg", "wind_direction_deg"):
        strongest = max(winds, key=lambda hour: hour.wind_kph or 0)
        direction = strongest.wind_direction_deg
        values["wind_direction_deg"] = None if direction is None else round(direction)
    dews = [
        dew_point(hour.temperature_c, hour.humidity_pct)
        for hour in hours
        if hour.temperature_c is not None and hour.humidity_pct is not None
    ]
    if dews:
        values["dew_point_c"] = round(max(dews), 1)
        sources["dew_point_c"] = sources["humidity_pct"]
    return WeatherPeriod(
        start=start, end=end, **values, sources=sources, partial=partial
    )


# Values set by hand


def with_edits(
    day: WeatherDay, edits: tuple[Mapping[str, Any], Mapping[str, Any]]
) -> WeatherDay:
    """The day with other values for its morning and evening. The original is kept."""
    if not any(edits):
        return day
    halves = [
        _edit(half, changes)
        for half, changes in zip((day.morning, day.evening), edits, strict=True)
    ]
    return make_day(day.date, day.lat, day.lon, day.issued, halves[0], halves[1])


def _edit(half: WeatherPeriod, changes: Mapping[str, Any]) -> WeatherPeriod:
    marks = {name: EDITED if name in half.sources else TYPED for name in changes}
    return half.model_copy(
        update={
            **changes,
            "sources": {**half.sources, **marks},
            "partial": [name for name in half.partial if name not in changes],
        }
    )


def by_hand(half: WeatherPeriod) -> set[str]:
    return {name for name, source in half.sources.items() if source in BY_HAND}


# Rating


def has_hours(hours: Sequence[WeatherHour]) -> bool:
    return any(hour.sources for hour in hours)


def hours_to_rate(
    half: WeatherPeriod, hours: Sequence[WeatherHour]
) -> list[WeatherHour]:
    """The hours of a half day with any values set by hand, which are for all of it.

    Without hours, stand-ins for its hottest and coldest, with the worst of the rest.
    """
    if not has_hours(hours):
        return _worst_hours(half)
    changed = by_hand(half)
    return _change_hours(half, without_past(hours), changed) if changed else list(hours)


def rate_half(
    system: System, half: WeatherPeriod, hours: Sequence[WeatherHour]
) -> Effect:
    effect = rate_period(system, hours_to_rate(half, hours))
    if has_hours(hours):
        return effect
    return Effect(effect.level, effect.codes, [], effect.missing)  # no times to show


def _worst_hours(half: WeatherPeriod) -> list[WeatherHour]:
    shared = {name: getattr(half, name) for name in SHARED if name in half.sources}
    if half.weather is not None:
        shared["weather"] = [WeatherItem.from_text(text) for text in half.weather]
    hours = []
    for n, temperature in enumerate((half.temp_max_c, half.temp_min_c)):
        start, values = half.start + n * HOUR, dict(shared)
        if temperature is not None:
            values["temperature_c"] = temperature
            humidity = half.humidity_pct
            if half.dew_point_c is not None:
                # The highest humidity is at the coldest time, not the hottest.
                humidity = humidity_at(temperature, half.dew_point_c)
            values |= _feels_like(temperature, humidity, half.wind_kph)
        sources = dict.fromkeys(values, "half day")
        hours.append(WeatherHour(start=start, **values, sources=sources))
    # One with nothing known would be taken for an hour that has passed if it is first.
    if hours[1].sources and not hours[0].sources:
        hours.reverse()
    return hours


def _feels_like(
    temperature: float, humidity: float | None, wind_kph: float | None
) -> dict[str, float]:
    # When humidity or wind does not matter at this temperature, any value will do.
    found = {}
    dry, calm = heat_index(temperature, 0), wind_chill(temperature, 0)
    if humidity is not None:
        found["heat_index_c"] = heat_index(temperature, humidity)
    elif dry == temperature:
        found["heat_index_c"] = dry
    if wind_kph is not None:
        found["wind_chill_c"] = wind_chill(temperature, wind_kph)
    elif wind_chill(temperature, 50) == temperature:
        found["wind_chill_c"] = calm
    return found


def _change_hours(
    half: WeatherPeriod, hours: list[WeatherHour], changed: set[str]
) -> list[WeatherHour]:
    values = {name: getattr(half, name) for name in SHARED if name in changed}
    if "weather" in changed:
        values["weather"] = [WeatherItem.from_text(t) for t in half.weather or []]
    temperatures = _change_temperatures(half, hours, changed)
    feels = {"temp_max_c", "temp_min_c", "wind_kph", "humidity_pct"} & changed
    result = []
    for hour, temperature in zip(hours, temperatures, strict=True):
        update: dict[str, Any] = dict(values)
        if temperature is not None:
            update["temperature_c"] = temperature
            if feels:
                humidity = values.get("humidity_pct", hour.humidity_pct)
                wind = values.get("wind_kph", hour.wind_kph)
                update |= _feels_like(temperature, humidity, wind)
        sources = {**hour.sources, **dict.fromkeys(update, EDITED)}
        result.append(hour.model_copy(update={**update, "sources": sources}))
    return result


def _change_temperatures(
    half: WeatherPeriod, hours: list[WeatherHour], changed: set[str]
) -> list[float | None]:
    """Hourly temperatures, stretched to reach a new high or low at the same times."""
    now = [hour.temperature_c for hour in hours]
    known = [value for value in now if value is not None]
    if not {"temp_max_c", "temp_min_c"} & changed:
        return list(now)
    old_low, old_high = (min(known), max(known)) if known else (0.0, 0.0)
    low = half.temp_min_c if "temp_min_c" in changed or not known else old_low
    high = half.temp_max_c if "temp_max_c" in changed or not known else old_high
    low = high if low is None else low
    high = low if high is None else high
    if low is None or high is None:
        return list(now)
    if old_low == old_high:  # nothing to stretch, so make sure that both are rated
        return [high, *[low] * (len(hours) - 1)]
    size = (high - low) / (old_high - old_low)
    return [None if t is None else low + (t - old_low) * size for t in now]
