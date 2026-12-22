import datetime as dt
import math
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from zoneinfo import ZoneInfo

from astral import Observer, SunDirection, moon, sun
from astral.julian import julianday, julianday_to_juliancentury

from weather_light.core.models import LIGHT_FIELDS, LightDay

UTC = dt.UTC
HORIZON = 0.833  # degrees below at sunrise and sunset: refraction and sun's radius
CIVIL = 6  # degrees below the horizon for BMCT and EECT
NAUTICAL = 12  # degrees below the horizon for BMNT and EENT
SUN_PASSES = 5  # enough to settle within seconds except near polar day and night
NUDGE = 0.25  # degrees of longitude, about one minute of time
J2000 = 2451545  # Julian day that astral counts moon positions from

# Finds an event on or about a date, or None if there is none.
EventFinder = Callable[[Observer, dt.date], dt.datetime | None]


class AstralLightSource:
    """Light data calculated offline from position and date."""

    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        observer = Observer(latitude=lat, longitude=lon)
        zone = ZoneInfo(time_zone)
        return [
            _light_day(observer, zone, start + dt.timedelta(days=offset))
            for offset in range(days)
        ]


def _light_day(observer: Observer, zone: ZoneInfo, day: dt.date) -> LightDay:
    def on_day(find: EventFinder) -> dt.datetime | None:
        return _on_local_date(find, observer, day, zone)

    return LightDay(
        date=day,
        lat=observer.latitude,
        lon=observer.longitude,
        bmnt=on_day(partial(_sun_event, NAUTICAL, SunDirection.RISING)),
        bmct=on_day(partial(_sun_event, CIVIL, SunDirection.RISING)),
        sunrise=on_day(partial(_sun_event, HORIZON, SunDirection.RISING)),
        sunset=on_day(partial(_sun_event, HORIZON, SunDirection.SETTING)),
        eect=on_day(partial(_sun_event, CIVIL, SunDirection.SETTING)),
        eent=on_day(partial(_sun_event, NAUTICAL, SunDirection.SETTING)),
        moonrise=on_day(partial(_moon_event, moon.moonrise)),
        moonset=on_day(partial(_moon_event, moon.moonset)),
        moon_illum_pct=_moon_illum_pct(
            dt.datetime.combine(day, dt.time(12), zone).astimezone(UTC)
        ),
        sources=dict.fromkeys(LIGHT_FIELDS, "calculated"),
    )


def _on_local_date(
    find: EventFinder, observer: Observer, day: dt.date, zone: ZoneInfo
) -> dt.datetime | None:
    """The first event on local date `day`, in UTC, or None if there is none.

    A local day spans two UTC dates, and astral misses events near midnight
    when asked for a local date. So ask in UTC for the dates around it and choose.
    """
    for offset in (-1, 0, 1):
        when = find(observer, day + dt.timedelta(days=offset))
        if when is not None and when.astimezone(zone).date() == day:
            return when
    return None


def _sun_event(
    depression: float, direction: SunDirection, observer: Observer, solar_date: dt.date
) -> dt.datetime | None:
    """When the sun's centre is `depression` degrees below the horizon, in UTC.

    Not astral's sunrise() or dawn(), which lose events near midnight UTC and correct
    twilight for refraction. This works outwards from noon by the sun, and repeats
    with the sun's position at the time found until that time settles.
    """
    mean_noon = dt.datetime.combine(solar_date, dt.time(12), UTC) - dt.timedelta(
        minutes=4 * observer.longitude
    )
    when = mean_noon
    for _ in range(SUN_PASSES):
        century = julianday_to_juliancentury(_julian_day(when))
        try:
            angle = sun.hour_angle(
                observer.latitude,
                sun.sun_declination(century),
                90 + depression,
                direction,
            )
        except ValueError:  # the sun does not reach that height on this date
            return None
        when = mean_noon - dt.timedelta(
            minutes=sun.eq_of_time(century) + 4 * math.degrees(angle)
        )
    return when


def _julian_day(when: dt.datetime) -> float:
    midnight = when.replace(hour=0, minute=0, second=0, microsecond=0)
    return julianday(when.date()) + (when - midnight) / dt.timedelta(days=1)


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


def _moon_illum_pct(when: dt.datetime) -> int:
    """Percent of the moon's disc that is lit at a time in UTC.

    Uses the angle between sun and moon, because astral's own moon.phase() is off
    by up to 5 points.
    """
    julian = _julian_day(when)
    century = julianday_to_juliancentury(julian)
    sun_ra = math.radians(sun.sun_rt_ascension(century))
    sun_dec = math.radians(sun.sun_declination(century))
    position = moon.moon_position(julian - J2000)
    cos_angle = math.sin(sun_dec) * math.sin(position.declination) + math.cos(
        sun_dec
    ) * math.cos(position.declination) * math.cos(sun_ra - position.right_ascension)
    return round((1 - cos_angle) / 2 * 100)
