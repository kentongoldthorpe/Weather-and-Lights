import datetime as dt
from dataclasses import dataclass
from enum import StrEnum
from zoneinfo import ZoneInfo

from weather_light.core.models import LightDay

MARGIN = 2  # days of light data needed on each side of the first and last night

# What each event changes from and to.
SUN_CHANGES = {
    "bmnt": ("night", "twilight"),
    "sunrise": ("twilight", "day"),
    "sunset": ("day", "twilight"),
    "eent": ("twilight", "night"),
}
MOON_CHANGES = {"moonrise": ("down", "up"), "moonset": ("up", "down")}


class Light(StrEnum):
    DAY = "day"
    TWILIGHT = "twilight"
    MOONLIGHT = "moonlight"
    NIGHT = "night"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Span:
    start: dt.datetime
    end: dt.datetime
    light: Light


@dataclass(frozen=True)
class Night:
    """Local noon to local noon."""

    evening: dt.date
    start: dt.datetime
    end: dt.datetime
    spans: list[Span]
    events: dict[str, dt.datetime]
    moon_illum_pct: int  # around midnight
    moon_waxing: bool


def nights(rows: list[LightDay], zone: ZoneInfo) -> list[Night]:
    """The nights in rows that have MARGIN extra dates at both ends."""
    return [
        _night(rows, index, zone) for index in range(MARGIN, len(rows) - MARGIN - 1)
    ]


def _night(rows: list[LightDay], index: int, zone: ZoneInfo) -> Night:
    evening, morning = rows[index], rows[index + 1]
    start, end = (
        dt.datetime.combine(row.date, dt.time(12), zone).astimezone(dt.UTC)
        for row in (evening, morning)
    )
    sun, moon = _events(rows, SUN_CHANGES), _events(rows, MOON_CHANGES)
    inside = [(when, name) for when, name in sun + moon if start <= when < end]
    edges = sorted({start, end, *(when for when, _ in inside)})
    spans: list[Span] = []
    for left, right in zip(edges, edges[1:], strict=False):
        light = _light(_state(sun, SUN_CHANGES, left), _state(moon, MOON_CHANGES, left))
        if spans and spans[-1].light == light:
            spans[-1] = Span(spans[-1].start, right, light)
        else:
            spans.append(Span(left, right, light))
    return Night(
        evening=evening.date,
        start=start,
        end=end,
        spans=spans,
        events={name: when for when, name in inside},
        # Rows are for noon, so the middle of the night is halfway between two.
        moon_illum_pct=round((evening.moon_illum_pct + morning.moon_illum_pct) / 2),
        moon_waxing=morning.moon_illum_pct >= evening.moon_illum_pct,
    )


def _events(
    rows: list[LightDay], names: dict[str, tuple[str, str]]
) -> list[tuple[dt.datetime, str]]:
    return sorted(
        (when, name)
        for row in rows
        for name in names
        if (when := getattr(row, name)) is not None
    )


def _state(
    events: list[tuple[dt.datetime, str]],
    changes: dict[str, tuple[str, str]],
    when: dt.datetime,
) -> str | None:
    """The state from the last event, or else from the next one."""
    before = [name for time, name in events if time <= when]
    if before:
        return changes[before[-1]][1]
    return changes[events[0][1]][0] if events else None


def _light(sun: str | None, moon: str | None) -> Light:
    if sun is None or (sun == "night" and moon is None):
        return Light.UNKNOWN
    if sun == "night" and moon == "up":
        return Light.MOONLIGHT
    return Light(sun)
