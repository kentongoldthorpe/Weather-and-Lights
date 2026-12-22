"""An estimate of thermal crossover, when a target and its background match.

It works out the surface temperature of unheated steel and of bare ground from the
forecast, by adding up the heat each gains and loses. docs/chart-decisions.md gives the
method and its limits.
"""

import datetime as dt
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

STEP = dt.timedelta(minutes=2)
WARM_UP_DAYS = 3  # repeats of the first day, for the ground to settle
STEFAN_BOLTZMANN = 5.67e-8  # W/m2K4
KELVIN = 273.15
LAYERS = 12
LAYER_GROWTH = 1.35  # each layer of ground is this much thicker than the last
TOP_LAYER = 0.01  # metres


@dataclass(frozen=True)
class Conditions:
    """The weather at one hour."""

    time: dt.datetime
    sun_elevation: float  # degrees
    air_c: float
    humidity_pct: float
    wind_kph: float
    sky_cover_pct: float


@dataclass(frozen=True)
class Steel:
    name: str
    thickness: float  # metres
    absorbs: float = 0.85  # part of sunlight, for dull dark paint
    emits: float = 0.92


@dataclass(frozen=True)
class Ground:
    name: str
    conductivity: float  # W/mK
    heat_capacity: float  # J/m3K
    absorbs: float
    wetness: float  # evaporation, as a part of that from open water
    emits: float = 0.95


# An estimate is the spread of crossover times over each pair of target and background.
# Thickness is what changes the time most, so thin and thick steel are kept apart.
THIN = (Steel("2 mm steel", 0.002), Steel("6 mm steel", 0.006))
THICK = (Steel("12 mm steel", 0.012), Steel("25 mm steel", 0.025))
BACKGROUNDS = (
    Ground("dry soil", 0.4, 1.4e6, absorbs=0.70, wetness=0.0),
    Ground("damp soil", 1.4, 2.4e6, absorbs=0.80, wetness=0.2),
)
STEEL_HEAT_CAPACITY = 3.7e6  # J/m3K


@dataclass(frozen=True)
class Crossing:
    time: dt.datetime
    target_warming: bool  # whether the target becomes the warmer of the two


@dataclass(frozen=True)
class Window:
    """The spread of crossover times, over the pairs that have one."""

    start: dt.datetime
    end: dt.datetime
    always: bool  # whether every pair has one
    partial: bool  # whether the forecast covers only some of the time searched


@dataclass(frozen=True)
class CrossoverDay:
    """A window is None if there is no crossover, or if it is not known."""

    morning: Window | None
    evening: Window | None
    morning_known: bool
    evening_known: bool


# Where to look, from when the sun is highest. Thick steel can be hours late.
MORNING = (dt.timedelta(hours=-11), dt.timedelta(hours=3))
EVENING = (dt.timedelta(hours=0), dt.timedelta(hours=13))


def crossover_days(
    hours: Sequence[Conditions],
    noons: Sequence[dt.datetime],
    targets: Sequence[Steel],
) -> list[CrossoverDay]:
    """Windows for each day, given when the sun is highest on it.

    The hours must follow each other without gaps, and cover at least a day.
    """
    pairs = crossings(hours, targets)
    first, last = hours[0].time, hours[-1].time

    def window(
        times: list[dt.datetime | None], start: dt.datetime, end: dt.datetime
    ) -> tuple[Window | None, bool]:
        found = [time for time in times if time and start <= time < end]
        partial = first > start or last < end
        if not found:
            return None, not partial
        always = len(found) == len(times)
        return Window(min(found), max(found), always, partial), True

    days = []
    for noon in noons:
        nearest = min(hours, key=lambda hour: abs(hour.time - noon))
        if nearest.sun_elevation <= 0:  # polar night, with too little to go on
            days.append(CrossoverDay(None, None, False, False))
            continue
        spells = [warm_spell(pair, noon, first, last) for pair in pairs]
        starts, ends = [a for a, _ in spells], [b for _, b in spells]
        morning, morning_known = window(starts, noon + MORNING[0], noon + MORNING[1])
        evening, evening_known = window(ends, noon + EVENING[0], noon + EVENING[1])
        days.append(CrossoverDay(morning, evening, morning_known, evening_known))
    return days


def warm_spell(
    pair: Sequence[Crossing], noon: dt.datetime, first: dt.datetime, last: dt.datetime
) -> tuple[dt.datetime | None, dt.datetime | None]:
    """The day's longest time with the target warmer: when it starts and ends.

    On a cloudy night the two can be almost the same temperature for hours and cross
    many times, which would hide the main change from cooler to warmer and back. An end
    is None if it is outside the forecast.
    """
    spells: list[tuple[dt.datetime | None, dt.datetime | None]] = []
    start = None
    for crossing in pair:
        if crossing.target_warming:
            start = crossing.time
        else:
            spells.append((start, crossing.time))
    if pair and pair[-1].target_warming:
        spells.append((start, None))

    def length(spell: tuple[dt.datetime | None, dt.datetime | None]) -> dt.timedelta:
        begins = max(spell[0] or first, noon + MORNING[0])
        return min(spell[1] or last, noon + EVENING[1]) - begins

    longest = max(spells, key=length, default=(None, None))
    if longest != (None, None) and length(longest) <= dt.timedelta(0):
        return None, None
    return longest


def crossings(
    hours: Sequence[Conditions], targets: Sequence[Steel]
) -> list[list[Crossing]]:
    """Crossover times for each pair of target and background."""
    weather = _steps(hours)
    steels = [_steel(steel, weather) for steel in targets]
    grounds = [_ground(ground, weather) for ground in BACKGROUNDS]
    return [
        _compare(weather, target, ground) for target in steels for ground in grounds
    ]


@dataclass(frozen=True)
class _Step:
    time: dt.datetime
    sunlight: float  # W/m2 on level ground
    sky: float  # heat radiated down by the sky, W/m2
    air: float  # K
    vapour: float  # kPa
    transfer: float  # to the air, W/m2K


def _steps(hours: Sequence[Conditions]) -> list[_Step]:
    steps = []
    for now, after in zip(hours, hours[1:], strict=False):
        count = round((after.time - now.time) / STEP)
        pairs = (
            (now.sun_elevation, after.sun_elevation),
            (now.air_c, after.air_c),
            (now.humidity_pct, after.humidity_pct),
            (now.wind_kph, after.wind_kph),
            (now.sky_cover_pct / 100, after.sky_cover_pct / 100),
        )
        for n in range(count):
            values = [a + (b - a) * n / count for a, b in pairs]
            steps.append(_step(now.time + n * STEP, *values))
    return steps


def _step(
    time: dt.datetime,
    elevation: float,
    air_c: float,
    humidity: float,
    wind_kph: float,
    cloud: float,
) -> _Step:
    height = math.sin(math.radians(elevation))
    # Haurwitz for a clear sky, and Kasten and Czeplak for cloud.
    clear = 1098 * height * math.exp(-0.059 / height) if height > 0 else 0.0
    sunlight = clear * (1 - 0.75 * cloud**3.4)
    vapour = humidity / 100 * _saturation(air_c)
    air = air_c + KELVIN
    # Brutsaert for a clear sky, which cloud brings closer to a perfect radiator.
    emits = 1.24 * (10 * vapour / air) ** (1 / 7)
    emits += (1 - emits) * 0.84 * cloud
    return _Step(
        time,
        sunlight,
        emits * STEFAN_BOLTZMANN * air**4,
        air,
        vapour,
        5.7 + 3.8 * wind_kph / 3.6,  # McAdams
    )


def _saturation(celsius: float) -> float:
    return 0.6108 * math.exp(17.27 * celsius / (celsius + 237.3))


def _gain(step: _Step, surface: float, absorbs: float, emits: float) -> float:
    return (
        absorbs * step.sunlight
        + emits * (step.sky - STEFAN_BOLTZMANN * surface**4)
        + step.transfer * (step.air - surface)
    )


def _warm_up(weather: list[_Step]) -> list[_Step]:
    """The first day repeated, and eased so that its end leads into its start.

    Without that, a day that ends colder than it began makes a jump between repeats,
    and steel follows it faster than soil, which looks like a crossover.
    """
    count = round(dt.timedelta(days=1) / STEP)
    day, after = weather[:count], weather[min(count, len(weather) - 1)]
    first = day[0]
    eased = []
    for n, step in enumerate(day):
        part = n / count
        eased.append(
            replace(
                step,
                sky=step.sky + (first.sky - after.sky) * part,
                air=step.air + (first.air - after.air) * part,
                vapour=max(step.vapour + (first.vapour - after.vapour) * part, 0),
                transfer=max(
                    step.transfer + (first.transfer - after.transfer) * part, 5.7
                ),
            )
        )
    return eased * WARM_UP_DAYS


def _steel(steel: Steel, weather: list[_Step]) -> list[float]:
    """Surface temperature at each step, heated and cooled from one side."""
    capacity = STEEL_HEAT_CAPACITY * steel.thickness
    warm_up = _warm_up(weather)
    temperature = weather[0].air
    found = []
    for step in warm_up + weather:
        found.append(temperature)
        gain = _gain(step, temperature, steel.absorbs, steel.emits)
        # The gain falls as it warms. Without this, thin steel is unsteady in wind.
        falls = step.transfer + 4 * steel.emits * STEFAN_BOLTZMANN * temperature**3
        seconds = STEP.total_seconds()
        temperature += gain * seconds / (capacity + falls * seconds)
    return found[len(warm_up) :]


def _ground(ground: Ground, weather: list[_Step]) -> list[float]:
    """Surface temperature at each step, with heat moving through layers below."""
    warm_up = _warm_up(weather)
    average = sum(step.air for step in warm_up) / len(warm_up)
    sizes = [TOP_LAYER * LAYER_GROWTH**n for n in range(LAYERS)]
    layers = [average] * LAYERS
    seconds = STEP.total_seconds()
    found = []
    for step in warm_up + weather:
        # Heat reaches the middle of the top layer from the surface above it.
        inward = 2 * ground.conductivity / sizes[0]
        surface = _surface(ground, step, layers[0], inward)
        found.append(surface)
        flows = [inward * (surface - layers[0])]
        for n in range(LAYERS - 1):
            apart = (sizes[n] + sizes[n + 1]) / 2
            flows.append(ground.conductivity * (layers[n] - layers[n + 1]) / apart)
        flows.append(0.0)
        for n in range(LAYERS):
            capacity = ground.heat_capacity * sizes[n]
            layers[n] += (flows[n] - flows[n + 1]) * seconds / capacity
    return found[len(warm_up) :]


def _surface(ground: Ground, step: _Step, below: float, inward: float) -> float:
    """The temperature at which the surface gains as much heat as it loses."""

    def excess(surface: float) -> float:
        drying = max(_saturation(surface - KELVIN) - step.vapour, 0)
        evaporation = ground.wetness * step.transfer * drying / 0.066
        return (
            _gain(step, surface, ground.absorbs, ground.emits)
            - evaporation
            - inward * (surface - below)
        )

    low, high = step.air - 60, step.air + 90
    for _ in range(18):
        middle = (low + high) / 2
        low, high = (middle, high) if excess(middle) > 0 else (low, middle)
    return (low + high) / 2


def _compare(
    weather: list[_Step], target: list[float], ground: list[float]
) -> list[Crossing]:
    found = []
    warmer = [a > b for a, b in zip(target, ground, strict=True)]
    for step, before, after in zip(weather[1:], warmer, warmer[1:], strict=False):
        if before != after:
            found.append(Crossing(step.time, after))
    return found
