"""Gives the thermal crossover estimate the forecast and the sun's height."""

import datetime as dt

from astral import Observer
from astral.sun import elevation, noon

from weather_light.adapters.chart_data import Place
from weather_light.core.models import WeatherHour
from weather_light.core.thermal import (
    THICK,
    THIN,
    Conditions,
    CrossoverDay,
    crossover_days,
)

HOUR = dt.timedelta(hours=1)
UNKNOWN = CrossoverDay(None, None, morning_known=False, evening_known=False)


def estimate_crossover(
    place: Place, dates: list[dt.date], hours: list[list[WeatherHour]]
) -> list[tuple[CrossoverDay, CrossoverDay]]:
    """For thin and thick steel on each date.

    The forecasts are for those dates and the one after.
    """
    observer = Observer(place.lat, place.lon)
    forecast = _unbroken(observer, [hour for day in hours for hour in day])
    if len(forecast) <= 24:  # the estimate needs a whole day to begin from
        return [(UNKNOWN, UNKNOWN)] * len(dates)
    noons = [noon(observer, date, place.zone) for date in dates]
    thin, thick = (crossover_days(forecast, noons, steel) for steel in (THIN, THICK))
    return list(zip(thin, thick, strict=True))


def _unbroken(observer: Observer, hours: list[WeatherHour]) -> list[Conditions]:
    """The first run of hours that have everything the estimate needs."""
    found: list[Conditions] = []
    for hour in hours:
        needed = (
            hour.temperature_c,
            hour.humidity_pct,
            hour.wind_kph,
            hour.sky_cover_pct,
        )
        if None not in needed:
            air, humidity, wind, sky = (value or 0.0 for value in needed)
            height = elevation(observer, hour.start, with_refraction=False)
            found.append(Conditions(hour.start, height, air, humidity, wind, sky))
        elif found:
            break
    return found
