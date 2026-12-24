"""What the charts say and where, for both the web page and PowerPoint.

docs/chart-decisions.md explains the layout.
"""

import datetime as dt
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from weather_light.core.effects import (
    UNLIKELY,
    Effect,
    Level,
    Thresholds,
    without_past,
)
from weather_light.core.half_days import (
    EDITED,
    TYPED,
    has_hours,
    hours_to_rate,
    rate_half,
)
from weather_light.core.models import (
    LightDay,
    WeatherDay,
    WeatherHour,
    WeatherItem,
    WeatherPeriod,
)
from weather_light.core.thermal import CrossoverDay, Window
from weather_light.core.timeline import Light, Night

TIMED = dt.timedelta(hours=48)  # after this, hours in a forecast are not trustworthy
CALM_KPH = 2
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
LETTERS = {Level.GREEN: "G", Level.AMBER: "A", Level.RED: "R", Level.UNKNOWN: "ND"}
LEVEL_KEY = {
    Level.GREEN: "no impact",
    Level.AMBER: "moderate impact",
    Level.RED: "severe impact",
    Level.UNKNOWN: "no data to rate",
}
LIGHT_KEY = {
    Light.DAY: "sunlight",
    Light.TWILIGHT: "twilight",
    Light.MOONLIGHT: "moonlight",
    Light.NIGHT: "dark",
    Light.UNKNOWN: "no data",
}
SOURCE_NAMES = {
    "usno": "US Naval Observatory",
    "nws": "National Weather Service",
    "calculated": "calculated",
    "file": "a file",
    EDITED: "edited by hand",
    TYPED: "typed in",
}

# The light chart is drawn in these units.
DRAWING_WIDTH, ROW_HEIGHT = 1100, 96
BAR_LEFT, BAR_WIDTH, BAR_TOP, BAR_HEIGHT = 70, 960, 34, 30
MOON_X, MOON_Y, MOON_RADIUS = 48, 78, 10  # under the date
LABEL_CHARACTER = 7.6  # allowance for the width of one
NAME_COLORS = {
    Light.DAY: "black",
    Light.TWILIGHT: "white",
    Light.MOONLIGHT: "dark",
    Light.NIGHT: "white",
    Light.UNKNOWN: "dark",
}


@dataclass(frozen=True)
class Place:
    lat: float
    lon: float
    time_zone: str

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.time_zone)

    @property
    def text(self) -> str:
        north, east = "N" if self.lat >= 0 else "S", "E" if self.lon >= 0 else "W"
        return f"{abs(self.lat):.4f}° {north}, {abs(self.lon):.4f}° {east}"


@dataclass(frozen=True)
class Heading:
    title: str
    place: str
    zone: str  # with the UTC offset, because the manual's chart leaves it out
    issued: str = ""
    detail: str = ""  # which kind of values the chart is from


def _heading(
    title: str,
    place: Place,
    days: Sequence[dt.date],
    issued: str = "",
    detail: str = "",
) -> Heading:
    offsets = {
        dt.datetime.combine(day, dt.time(12), place.zone).strftime("%z") for day in days
    }
    names = " / ".join(f"UTC{o[:3]}:{o[3:]}" for o in sorted(offsets))
    return Heading(title, place.text, f"{place.time_zone} ({names})", issued, detail)


def _sources(rows: Sequence[LightDay | WeatherDay | WeatherPeriod]) -> str:
    keys = dict.fromkeys(key for row in rows for key in row.sources.values())
    return ", ".join(SOURCE_NAMES.get(key, key) for key in keys)


def _clock(when: dt.datetime | None, zone: ZoneInfo) -> str:
    return "none" if when is None else when.astimezone(zone).strftime("%H%M")


# Light chart


@dataclass(frozen=True)
class Label:
    x: float
    y: float
    text: str
    anchor: str = "start"  # or "middle" or "end"
    bold: bool = False
    # On a bar, "black" or "white", or "dark" for black with a white edge.
    color: str = "page"


@dataclass(frozen=True)
class Bar:
    x: float
    width: float
    light: Light
    title: str


@dataclass(frozen=True)
class NightRow:
    ticks: list[float]
    bars: list[Bar]
    labels: list[Label]
    moon: list[tuple[float, float]]  # outline of the lit part, around its centre
    moon_name: str
    name: str
    times: list[str]  # one for each of TIMES, for readers who cannot see the drawing


@dataclass(frozen=True)
class LightChart:
    heading: Heading
    rows: list[NightRow]
    notes: list[str]


def light_chart(place: Place, nights: list[Night], rows: list[LightDay]) -> LightChart:
    return LightChart(
        _heading("Light and illumination", place, [n.evening for n in nights]),
        [_night(night, place) for night in nights],
        [
            "BMNT begin morning nautical twilight, SR sunrise, SS sunset, EENT end "
            "evening nautical twilight, MR moonrise, MS moonset. The percentage is how "
            "much of the moon's disc is lit around midnight. It does not allow for "
            f"cloud or terrain. Sources: {_sources(rows)}."
        ],
    )


def _night(night: Night, place: Place) -> NightRow:
    zone = place.zone
    total = night.end - night.start

    def x(when: dt.datetime) -> float:
        return round(BAR_LEFT + BAR_WIDTH * ((when - night.start) / total), 1)

    ticks, labels = [], []
    hour = night.start
    while hour <= night.end:
        ticks.append(x(hour))
        labels.append(Label(x(hour), BAR_TOP - 7, _clock(hour, zone), "middle"))
        hour += dt.timedelta(hours=2)
    bars = [
        Bar(
            x(span.start),
            round(x(span.end) - x(span.start), 1),
            span.light,
            f"{LIGHT_KEY[span.light]} "
            f"{_clock(span.start, zone)}–{_clock(span.end, zone)}",
        )
        for span in night.spans
    ]
    middle = BAR_TOP + 20
    labels += _bar_labels(bars, f"{night.moon_illum_pct}%", middle)
    # Two lines below the bar, so that sun and moon labels cannot meet.
    bottom = BAR_TOP + BAR_HEIGHT
    labels += _event_labels(night, SUN, x, bottom + 13, zone)
    labels += _event_labels(night, MOON, x, bottom + 27, zone)
    morning = night.evening + dt.timedelta(days=1)
    right = BAR_LEFT + BAR_WIDTH + 8
    labels += [
        Label(BAR_LEFT - 8, middle, f"{night.evening:%d %b}", "end", bold=True),
        Label(right, middle, f"{morning:%d %b}", bold=True),
    ]
    percent = night.moon_illum_pct
    lit_right = night.moon_waxing == (place.lat >= 0)
    return NightRow(
        ticks,
        bars,
        labels,
        _moon_outline(percent / 100, lit_right),
        f"{_phase(percent, night.moon_waxing)}, {percent}% lit",
        f"{night.evening:%d %b} to {morning:%d %b}",
        _times(night, zone),
    )


def _bar_labels(bars: list[Bar], percent: str, y: int) -> list[Label]:
    """A name on each bar with room for it, and how much of the moon is lit."""
    labels = []
    room = {n: bar.width for n, bar in enumerate(bars)}
    names = {n: LIGHT_KEY[bar.light] for n, bar in enumerate(bars)}
    moonlit = [n for n, bar in enumerate(bars) if bar.light == Light.MOONLIGHT]
    if moonlit:
        n = max(moonlit, key=lambda n: bars[n].width)
        longest = bars[n]
        both = f"{names[n]} {percent}"
        if _fits(both, longest.width):
            names[n] = both
        elif longest.width >= 34:
            names[n] = percent
            room[n] = math.inf
        else:  # too short, so put it in the dark beside it
            dark_after = n + 1 < len(bars) and bars[n + 1].light == Light.NIGHT
            at = longest.x + longest.width + 20 if dark_after else longest.x - 20
            labels.append(Label(at, y, percent, "middle", bold=True, color="white"))
            beside = n + 1 if dark_after else n - 1
            if beside >= 0:
                room[beside] -= 80  # the name is in the middle, so both sides lose 40
    for n, bar in enumerate(bars):
        if _fits(names[n], room[n]):
            at, color = bar.x + bar.width / 2, NAME_COLORS[bar.light]
            bold = "%" in names[n]
            labels.append(Label(at, y, names[n], "middle", bold=bold, color=color))
    return labels


def _fits(text: str, width: float) -> bool:
    return LABEL_CHARACTER * len(text) + 4 <= width


def _times(night: Night, zone: ZoneInfo) -> list[str]:
    times = [_clock(night.events.get(name), zone) for name in TIMES if name in SUN]
    if "moonrise" in night.events or "moonset" in night.events:
        moon = [_clock(night.events.get(name), zone) for name in MOON]
    else:
        moon = [_moon_without_events(night)] * len(MOON)
    percent = night.moon_illum_pct
    return [*times, *moon, f"{percent}%, {_phase(percent, night.moon_waxing)}"]


def _moon_without_events(night: Night) -> str:
    lights = {span.light for span in night.spans}
    if Light.MOONLIGHT in lights:
        return "up throughout"
    if Light.UNKNOWN in lights:
        return "no data"
    return "down throughout" if Light.NIGHT in lights else "none"


def _phase(percent: int, waxing: bool) -> str:
    if percent <= 1:
        return "new moon"
    if percent >= 99:
        return "full moon"
    if 45 <= percent <= 55:
        return "first quarter" if waxing else "last quarter"
    shape = "crescent" if percent < 50 else "gibbous"
    return f"{'waxing' if waxing else 'waning'} {shape}"


def _moon_outline(lit: float, lit_right: bool) -> list[tuple[float, float]]:
    """Down the edge of the disc, and back up the line between light and dark."""
    side = 1 if lit_right else -1
    steps = [math.pi * n / 16 for n in range(17)]
    edge = [(math.sin(a), -math.cos(a)) for a in steps]
    inner = [((1 - 2 * lit) * x, y) for x, y in reversed(edge)]
    return [
        (round(side * x * MOON_RADIUS, 2), round(y * MOON_RADIUS, 2))
        for x, y in edge + inner[1:-1]
    ]


EVENT_CODES = {
    "sunset": "SS",
    "eent": "EENT",
    "bmnt": "BMNT",
    "sunrise": "SR",
    "moonrise": "MR",
    "moonset": "MS",
}
SUN, MOON = ("sunset", "eent", "bmnt", "sunrise"), ("moonrise", "moonset")
TIMES = {
    "sunset": "Sunset (SS)",
    "eent": "End of evening nautical twilight (EENT)",
    "bmnt": "Start of morning nautical twilight (BMNT)",
    "sunrise": "Sunrise (SR)",
    "moonrise": "Moonrise (MR)",
    "moonset": "Moonset (MS)",
    "moon": "Moon lit",
}


def _event_labels(
    night: Night,
    names: tuple[str, ...],
    x: Callable[[dt.datetime], float],
    y: int,
    zone: ZoneInfo,
) -> list[Label]:
    """Labels at their times, moved right where they would run together."""
    labels = []
    free_from = float(BAR_LEFT)
    for when, name in sorted((night.events[n], n) for n in names if n in night.events):
        text = f"{EVENT_CODES[name]} {_clock(when, zone)}"
        width = LABEL_CHARACTER * len(text)
        start = max(x(when) - width / 2, free_from)
        start = min(start, BAR_LEFT + BAR_WIDTH - width)
        free_from = start + width + 6
        labels.append(Label(round(start, 1), y, text))
    if not labels and "moonrise" in names and "eent" in night.events:
        state = _moon_without_events(night)
        text = "moon: no data" if state == "no data" else f"moon {state}"
        labels.append(Label(BAR_LEFT, y, text))
    return labels


# Weather chart


@dataclass(frozen=True)
class Cell:
    lines: list[str]
    span: int = 1  # periods
    level: Level | None = None
    small: tuple[str, ...] = ()
    picture: str = ""
    wind_from: int | None = None  # degrees


@dataclass(frozen=True)
class Row:
    name: str
    cells: list[Cell]


@dataclass(frozen=True)
class WeatherChart:
    heading: Heading
    dates: list[str]
    rows: list[Row]
    effects: list[Row]
    notes: list[str]
    effect_notes: list[str]
    periods: tuple[str, str] = ("0000–1200", "1200–2400")


BY_HOUR = (
    "Each block is rated by its worst hour. The hours shown are when it is at that "
    "rating, and are left out more than 48 hours after the forecast was issued. "
    "Severe weather that is only a slight chance is rated amber. "
    '"10–12 only" means earlier hours have passed.'
)
BY_HALF_DAY = (
    "There are no hours, so each block is rated by the worst values of its half day "
    "together. It can be worse than a rating from hours, but not better."
)


def weather_chart(
    place: Place,
    days: list[WeatherDay],
    hours: list[list[WeatherHour]],
    light: list[LightDay],
    thresholds: Thresholds,
    crossover: list[tuple[CrossoverDay, CrossoverDay]],
    original: list[WeatherDay] | None = None,
) -> WeatherChart:
    """`original` is the same days before any values were edited."""
    zone, issued = place.zone, days[0].issued
    halves = [half for day in days for half in (day.morning, day.evening)]
    before = [h for day in original or days for h in (day.morning, day.evening)]
    hourly = any(has_hours(day) for day in hours)
    edited = any(EDITED in half.sources.values() for half in halves)
    inside = [
        [hour for hour in hours[n // 2] if half.start <= hour.start < half.end]
        for n, half in enumerate(halves)
    ]
    rows = [
        Row(
            "Weather",
            [
                Cell(
                    [_weather_text(half, forecast)],
                    picture=_picture(half, forecast),
                    small=_weather_marks(half, was, forecast),
                )
                for half, was, forecast in zip(halves, before, inside, strict=True)
            ],
        ),
        Row(
            "Wind",
            [
                Cell(
                    [_wind(half)],
                    wind_from=_wind_direction(half),
                    small=_mark(half, was, WIND_FIELDS, _wind),
                )
                for half, was in zip(halves, before, strict=True)
            ],
        ),
        Row(
            "Visibility",
            [
                Cell(
                    [_visibility(half)],
                    small=_mark(half, was, ("visibility_m",), _visibility),
                )
                for half, was in zip(halves, before, strict=True)
            ],
        ),
        Row(
            "Ceiling",
            [
                Cell([_ceiling(half)], small=_mark(half, was, ("ceiling_m",), _ceiling))
                for half, was in zip(halves, before, strict=True)
            ],
        ),
        Row(
            "Precipitation",
            [
                Cell(
                    _precipitation(half),
                    small=_mark(half, was, ("precip_mm",), _water),
                )
                for half, was in zip(halves, before, strict=True)
            ],
        ),
        Row(
            "Temperature",
            [
                Cell(
                    _temperature(day),
                    span=2,
                    small=_mark(day, was, ("high_c", "low_c"), _high_and_low),
                )
                for day, was in zip(days, original or days, strict=True)
            ],
        ),
        Row("Sun", [Cell(_sun(row, zone), span=2) for row in light]),
        Row("Moon", [Cell(_moon(row, zone), span=2) for row in light]),
        Row(
            "Crossover (est.)",
            [
                _crossover(estimate, forecast, zone)
                for estimate, forecast in zip(crossover, hours, strict=True)
            ],
        ),
    ]
    effects = []
    for system in thresholds.system:
        cells = []
        for half, forecast in zip(halves, inside, strict=True):
            effect = rate_half(system, half, forecast)
            rated_from = without_past(hours_to_rate(half, forecast))[0].start
            cells.append(_effect(effect, half, rated_from, issued, zone))
        effects.append(Row(system.name, cells))
    omitted = "; ".join(
        f"{system.name}: {', '.join(system.not_assessed)}"
        for system in thresholds.system
        if system.not_assessed
    )
    notes = [
        "The picture is the worst weather with at least a 25 percent chance, or else "
        "the sky. An asterisk marks a value for only part of the period.",
        "Crossover is an estimate of when unheated steel and bare soil match, from "
        "forecast sun, cloud, air temperature, humidity and wind: morning, then "
        "evening. Thin is 2 to 6 mm steel and thick is 12 to 25 mm, on dry to damp "
        "soil. Not for running vehicles, vegetation, snow or wet ground.",
        "Crossover is from the original hours, not the edited values, because it "
        "needs a value for each hour."
        if hourly and edited
        else "",
        "Crossover has no data because it needs a value for each hour."
        if not hourly
        else "",
        f"Sources: {_sources([*halves, *light])}.",
    ]
    effect_notes = [
        BY_HOUR if hourly else BY_HALF_DAY,
        "C clouds, H humidity, P precipitation, T temperature, TS thunderstorms, "
        'V visibility, W wind. "No C/V data" means the rating could be worse.',
        f"Not assessed: {omitted}." if omitted else "",
        f"Thresholds: {thresholds.source}.",
    ]
    return WeatherChart(
        _heading(
            f"{len(days)}-day forecast",
            place,
            [day.date for day in days],
            f"{issued.astimezone(zone):%d %b %H%M}" if issued else "",
            ("From hourly values" if hourly else "From half-day values")
            + (", with some edited by hand." if edited else "."),
        ),
        [f"{day.date:%a %d %b %y}" for day in days],
        rows,
        effects,
        [note for note in notes if note],
        [note for note in effect_notes if note],
    )


def _effect(
    effect: Effect,
    half: WeatherPeriod,
    rated_from: dt.datetime,
    issued: dt.datetime | None,
    zone: ZoneInfo,
) -> Cell:
    text = LETTERS[effect.level]
    if effect.codes:
        text += f": {'/'.join(effect.codes)}"
    late = issued is not None and half.start >= issued + TIMED
    times = "" if late else _spans(effect.spans, half, zone)
    if rated_from > half.start and not times:
        times = f"{_spans([(rated_from, half.end)], half, zone)} only"
    small = [times] if times else []
    if effect.missing and effect.level != Level.UNKNOWN:
        small.append(f"no {'/'.join(effect.missing)} data")
    return Cell([text], level=effect.level, small=tuple(small))


def _spans(
    spans: list[tuple[dt.datetime, dt.datetime]], half: WeatherPeriod, zone: ZoneInfo
) -> str:
    if not spans or spans == [(half.start, half.end)]:
        return ""

    def text(start: dt.datetime, end: dt.datetime) -> str:
        last = f"{end.astimezone(zone):%H}"
        return f"{start.astimezone(zone):%H}–{'24' if last == '00' else last}"

    if len(spans) > 2:
        return f"on and off {text(spans[0][0], spans[-1][1])}"
    return ", ".join(text(*span) for span in spans)


def _known(item: WeatherDay | WeatherPeriod, field: str, text: str) -> str:
    """Text with a mark if partial, or ND if there is no forecast."""
    if field not in item.sources:
        return "ND"
    return text + ("*" if field in item.partial else "")


WIND_FIELDS = ("wind_kph", "gust_kph", "wind_direction_deg")


def _mark[T: (WeatherDay, WeatherPeriod)](
    item: T, was: T, fields: Sequence[str], text: Callable[[T], str]
) -> tuple[str, ...]:
    """Says that a value was edited, and what it was if that is known."""
    if not any(item.sources.get(field) == EDITED for field in fields):
        return ()
    if any(was.sources.get(field) == EDITED for field in fields):
        return ("edited",)  # in a file, which does not keep the original
    return (f"edited, was {text(was)}",)


def _weather_marks(
    half: WeatherPeriod, was: WeatherPeriod, hours: list[WeatherHour]
) -> tuple[str, ...]:
    """Notes, and edits to cloud and humidity, which have no row of their own."""
    notes = "" if half.notes == "; ".join(half.weather or []) else half.notes
    marks = [f"{notes[:60]}…" if len(notes) > 60 else notes]
    marks += _mark(half, was, ("weather",), lambda old: _weather_text(old, hours))
    for field, name in (("sky_cover_pct", "cloud"), ("humidity_pct", "humidity")):

        def percent(item: WeatherPeriod, field: str = field) -> str:
            return f"{getattr(item, field):.0f}%"

        if edits := _mark(half, was, (field,), percent):
            marks.append(f"{name} {percent(half)} {edits[0]}")
    return tuple(mark for mark in marks if mark)


def _high_and_low(day: WeatherDay) -> str:
    return " / ".join(
        "ND" if celsius is None else f"{celsius * 1.8 + 32:.0f}°F"
        for celsius in (day.high_c, day.low_c)
    )


def _items(half: WeatherPeriod, hours: list[WeatherHour]) -> list[WeatherItem]:
    """The hours say most about the weather, unless it was set by hand."""
    hourly = any(hour.weather is not None for hour in hours)
    if hourly and half.sources.get("weather") not in (EDITED, TYPED):
        return [item for hour in hours for item in hour.weather or []]
    return [WeatherItem.from_text(text) for text in half.weather or []]


def _temperature(day: WeatherDay) -> list[str]:
    def text(name: str, field: str, celsius: float | None) -> str:
        if celsius is None:
            return f"{name} ND"
        both = f"{name} {celsius * 1.8 + 32:.0f}°F / {celsius:.0f}°C"
        return _known(day, field, both)

    return [text("High", "high_c", day.high_c), text("Low", "low_c", day.low_c)]


def _weather_text(half: WeatherPeriod, hours: list[WeatherHour]) -> str:
    """Each kind of weather at its likeliest, or how much cloud there is."""
    likeliest: dict[tuple[str, str | None], WeatherItem] = {}
    for item in _items(half, hours):
        key = (item.kind, item.intensity)
        if key not in likeliest or _likelihood(item) > _likelihood(likeliest[key]):
            likeliest[key] = item
    if likeliest:
        text = "; ".join(i.text.removeprefix("definite ") for i in likeliest.values())
        return _known(half, "weather", text.replace("thunderstorms", "T\u2011storms"))
    sky = half.sky_cover_pct
    if sky is None:
        return "ND" if half.weather is None else "no precipitation"
    names = ((12, "clear"), (37, "mostly clear"), (62, "partly cloudy"))
    text = next((name for limit, name in names if sky <= limit), None)
    text = text or ("mostly cloudy" if sky <= 87 else "cloudy")
    return _known(half, "sky_cover_pct", text)


PICTURES = {
    "thunderstorms": "thunder",
    "freezing_rain": "ice",
    "freezing_drizzle": "ice",
    "sleet": "ice",
    "hail": "ice",
    "snow": "snow",
    "snow_showers": "snow",
    "rain": "rain",
    "rain_showers": "rain",
    "drizzle": "rain",
    "fog": "fog",
    "freezing_fog": "fog",
    "ice_fog": "fog",
    "blowing_sand": "dust",
    "blowing_dust": "dust",
}
WORST_FIRST = ("thunder", "ice", "snow", "rain", "fog", "dust")


def _picture(half: WeatherPeriod, hours: list[WeatherHour]) -> str:
    """The worst weather with a fair chance, or else the sky. Empty if unknown."""
    found = {
        PICTURES.get(item.kind)
        for item in _items(half, hours)
        if item.coverage not in UNLIKELY
    }
    for picture in WORST_FIRST:
        if picture in found:
            return picture
    if half.sky_cover_pct is None:
        return ""
    if half.sky_cover_pct <= 12:
        return "clear"
    return "partly" if half.sky_cover_pct <= 62 else "cloudy"


def _likelihood(item: WeatherItem) -> int:
    order = ("slight_chance", "isolated", "patchy", "chance", "scattered", "areas")
    return order.index(item.coverage) if item.coverage in order else len(order)


def _wind(half: WeatherPeriod) -> str:
    if half.wind_kph is None:
        return "ND"
    if half.wind_kph < CALM_KPH:
        return _known(half, "wind_kph", "calm")
    text = f"{half.wind_kph / 1.852:.0f} kt"
    if half.gust_kph is not None and half.gust_kph > half.wind_kph:
        text = f"{half.wind_kph / 1.852:.0f}G{half.gust_kph / 1.852:.0f} kt"
    if half.wind_direction_deg is not None:
        text = f"{COMPASS[round(half.wind_direction_deg / 45) % 8]} {text}"
    return _known(half, "wind_kph", text)


def _wind_direction(half: WeatherPeriod) -> int | None:
    calm = half.wind_kph is None or half.wind_kph < CALM_KPH
    return None if calm else half.wind_direction_deg


def _visibility(half: WeatherPeriod) -> str:
    if half.visibility_m is None:
        return "ND"
    miles = half.visibility_m / 1609.344
    text = f"{miles:.0f} SM" if miles >= 3 else f"{miles:.1f} SM"
    if miles < 1:  # where limits are fractions, such as 1/4 and 5/8
        text = f"{miles:.2f} SM"
    return _known(half, "visibility_m", text)


def _ceiling(half: WeatherPeriod) -> str:
    if half.ceiling_m is None:
        return _known(half, "ceiling_m", "none")
    return _known(half, "ceiling_m", f"{round(half.ceiling_m / 0.3048, -2):,.0f} ft")


def _precipitation(half: WeatherPeriod) -> list[str]:
    chance = _known(half, "precip_chance_pct", f"{half.precip_chance_pct or 0:.0f}%")
    amounts = []
    for field, name, value in (
        ("precip_mm", "water", half.precip_mm),
        ("snow_mm", "snow", half.snow_mm),
    ):
        if value:
            inches = value / 25.4
            text = f"{inches:.2f} in {name}" if inches >= 0.01 else f"trace of {name}"
            amounts.append(_known(half, field, text))
    if "precip_chance_pct" not in half.sources and "precip_mm" in half.sources:
        return amounts or ["none"]
    return [chance, *amounts]


def _water(half: WeatherPeriod) -> str:
    return "ND" if half.precip_mm is None else f"{half.precip_mm / 25.4:.2f} in"


ROUND_TO = 30  # minutes, as the estimate is no better than that


def _crossover(
    estimates: tuple[CrossoverDay, CrossoverDay],
    hours: list[WeatherHour],
    zone: ZoneInfo,
) -> Cell:
    wet = any(
        PICTURES.get(item.kind) in ("thunder", "ice", "snow", "rain")
        and item.coverage not in UNLIKELY
        for hour in hours
        for item in hour.weather or []
    )
    lines = [
        f"{name} {_window(day.morning, day.morning_known, zone)}, "
        f"{_window(day.evening, day.evening_known, zone)}"
        for name, day in zip(("Thin", "Thick"), estimates, strict=True)
    ]
    estimated = any(day.morning or day.evening for day in estimates)
    return Cell(
        lines, span=2, small=("wet, so unreliable",) if wet and estimated else ()
    )


def _window(window: Window | None, known: bool, zone: ZoneInfo) -> str:
    if window is None:
        return "none" if known else "ND"
    # Outwards, so that rounding never hides part of it.
    size = ROUND_TO * 60
    start = dt.datetime.fromtimestamp(window.start.timestamp() // size * size, dt.UTC)
    end = dt.datetime.fromtimestamp(-(-window.end.timestamp() // size) * size, dt.UTC)
    text = f"{_clock(start, zone)}–{_clock(end, zone)}"
    if window.partial:
        return text + "*"
    return text if window.always else f"{text} or none"


def _sun(row: LightDay, zone: ZoneInfo) -> list[str]:
    return [
        f"BMNT {_clock(row.bmnt, zone)}, SR {_clock(row.sunrise, zone)}",
        f"SS {_clock(row.sunset, zone)}, EENT {_clock(row.eent, zone)}",
    ]


def _moon(row: LightDay, zone: ZoneInfo) -> list[str]:
    return [
        f"MR {_clock(row.moonrise, zone)}, MS {_clock(row.moonset, zone)}",
        f"{row.moon_illum_pct}% lit",
    ]
