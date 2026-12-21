import datetime as dt
import math
from collections.abc import Callable
from dataclasses import replace
from zoneinfo import ZoneInfo

from astral import Observer, moon
from astral.sun import sun

from weather_light.core.models import LightDay

UTC = dt.UTC
NAUTICAL = 12  # degrees below the horizon for BMNT and EENT
NUDGE = 0.25  # degrees of longitude, about one minute of time


class AstralLightSource:
    """Light data calculated offline from position and date."""

    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        observer = Observer(latitude=lat, longitude=lon)
        zone = ZoneInfo(time_zone)
        rows = []
        for offset in range(days):
            day = start + dt.timedelta(days=offset)
            daylight = sun(observer, date=day, tzinfo=zone)
            twilight = sun(
                observer, date=day, tzinfo=zone, dawn_dusk_depression=NAUTICAL
            )
            moonrise, moonset, illum = _moon_data(observer, day, zone)
            rows.append(
                LightDay(
                    date=day,
                    lat=lat,
                    lon=lon,
                    source="calculated",
                    bmnt=twilight["dawn"].astimezone(UTC),
                    sunrise=daylight["sunrise"].astimezone(UTC),
                    sunset=daylight["sunset"].astimezone(UTC),
                    eent=twilight["dusk"].astimezone(UTC),
                    moonrise=moonrise,
                    moonset=moonset,
                    moon_illum_pct=illum,
                )
            )
        return rows


def _moon_data(
    observer: Observer, day: dt.date, zone: ZoneInfo
) -> tuple[dt.datetime | None, dt.datetime | None, int]:
    """Moonrise and moonset in UTC (None when absent) and percent illuminated."""
    age = moon.phase(day)  # 0 is new, 14 is full, 28 is new again
    illum = round((1 - math.cos(2 * math.pi * age / 28)) / 2 * 100)
    return (
        _on_local_date(moon.moonrise, observer, day, zone),
        _on_local_date(moon.moonset, observer, day, zone),
        illum,
    )


def _on_local_date(
    find: Callable[..., dt.datetime | None],
    observer: Observer,
    day: dt.date,
    zone: ZoneInfo,
) -> dt.datetime | None:
    """The event that falls on local date `day`, in UTC, or None if there is none.

    A local day spans two UTC dates, and astral misses events near midnight UTC
    when asked for a local date. So ask in UTC for the dates around it and choose.
    """
    for offset in (-1, 0, 1):
        when = _moon_event(find, observer, day + dt.timedelta(days=offset))
        if when is not None and when.astimezone(zone).date() == day:
            return when
    return None


def _moon_event(
    find: Callable[..., dt.datetime | None], observer: Observer, utc_date: dt.date
) -> dt.datetime | None:
    try:
        return find(observer, utc_date, UTC)
    except ValueError as error:
        if "never" in str(error):  # "Moon never rises on this date"
            return None
    # astral 3.2 crashes when an event rounds to 24:00. Seen from slightly further
    # east it comes about a minute earlier, which avoids the crash.
    nudged = replace(observer, longitude=observer.longitude + NUDGE)
    return find(nudged, utc_date, UTC)
