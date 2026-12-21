import datetime as dt
import math
from zoneinfo import ZoneInfo

from astral import Observer, moon
from astral.sun import sun

from weather_light.core.models import LightDay

UTC = dt.UTC
NAUTICAL = 12  # degrees below the horizon for BMNT and EENT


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
    try:
        rise = moon.moonrise(observer, day, zone)
    except ValueError:
        rise = None
    try:
        down = moon.moonset(observer, day, zone)
    except ValueError:
        down = None
    age = moon.phase(day)  # 0 is new, 14 is full, 28 is new again
    illum = round((1 - math.cos(2 * math.pi * age / 28)) / 2 * 100)
    return (
        rise.astimezone(UTC) if rise else None,
        down.astimezone(UTC) if down else None,
        illum,
    )
