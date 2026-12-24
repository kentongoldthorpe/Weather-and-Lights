"""What the air feels like, for values that come without it.

The forecast service supplies these for its own hours. docs/formula-sources.md says
where the formulas are from.
"""

import math

NO_HEAT_INDEX_BELOW = 26  # degrees C; the service gives none when it is cooler
NO_WIND_CHILL_ABOVE = 10  # degrees C; the service gives none when it is warmer


def heat_index(celsius: float, humidity: float) -> float:
    """The temperature itself when it is too cool for a heat index."""
    if celsius < NO_HEAT_INDEX_BELOW:
        return celsius
    t, rh = celsius * 1.8 + 32, humidity
    simple = 0.5 * (t + 61 + (t - 68) * 1.2 + rh * 0.094)
    index = (simple + t) / 2
    if index >= 80:
        index = (
            -42.379
            + 2.04901523 * t
            + 10.14333127 * rh
            - 0.22475541 * t * rh
            - 0.00683783 * t * t
            - 0.05481717 * rh * rh
            + 0.00122874 * t * t * rh
            + 0.00085282 * t * rh * rh
            - 0.00000199 * t * t * rh * rh
        )
        if rh < 13 and 80 <= t <= 112:
            index -= (13 - rh) / 4 * math.sqrt((17 - abs(t - 95)) / 17)
        elif rh > 85 and 80 <= t <= 87:
            index += (rh - 85) / 10 * (87 - t) / 5
    return (index - 32) / 1.8


def wind_chill(celsius: float, wind_kph: float) -> float:
    """The temperature itself when it is too warm or calm for a wind chill."""
    mph = wind_kph / 1.609344
    if celsius > NO_WIND_CHILL_ABOVE or mph <= 3:
        return celsius
    t, v = celsius * 1.8 + 32, mph**0.16
    return (35.74 + 0.6215 * t - 35.75 * v + 0.4275 * t * v - 32) / 1.8


def dew_point(celsius: float, humidity: float) -> float:
    """The vapor pressure formula in thermal.py, solved for temperature."""
    part = math.log(max(humidity, 1) / 100) + 17.27 * celsius / (celsius + 237.3)
    return 237.3 * part / (17.27 - part)


def humidity_at(celsius: float, dew_point_c: float) -> float:
    """Relative humidity, from the same formula."""

    def power(t: float) -> float:
        return 17.27 * t / (t + 237.3)

    return min(100 * math.exp(power(dew_point_c) - power(celsius)), 100)
