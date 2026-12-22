"""Printable HTML pages. docs/chart-decisions.md explains how they are laid out."""

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from html import escape
from zoneinfo import ZoneInfo

from weather_light.core.effects import (
    Effect,
    Level,
    Thresholds,
    rate_period,
    without_past,
)
from weather_light.core.models import (
    LightDay,
    WeatherDay,
    WeatherHour,
    WeatherItem,
    WeatherPeriod,
)
from weather_light.core.timeline import Light, Night

TIMED = dt.timedelta(hours=48)  # after this, hours in a forecast are not trustworthy
CALM_KPH = 2
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")

STYLE = """
:root { color-scheme: light; }
body { margin: 0; padding-inline: 16px; padding-block: 16px; background: #fff;
  color: #0b0b0b; font: 14px/1.35 system-ui, sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
main { max-width: 1100px; margin: auto; }
h1 { font-size: 20px; margin: 0 0 4px; }
p { margin: 4px 0; }
.wide { overflow-x: auto; margin-block: 12px; }
svg text { font: 12px system-ui, sans-serif; fill: #0b0b0b; }
svg.nights { width: 100%; min-width: 760px; display: block; }
table { border-collapse: collapse; width: 100%; min-width: 900px;
  table-layout: fixed; font-size: 12px; }
th, td { border: 1px solid #c2c2c2; padding: 4px; text-align: center;
  overflow-wrap: anywhere; }
th { font-weight: 600; background: #f3f3f3; }
th.row { text-align: left; width: 104px; }
.day { border-left: 2px solid #0b0b0b; }
.key { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-block: 8px; }
.key span { display: inline-flex; align-items: center; gap: 6px; }
.key i { width: 28px; height: 16px; border: 1px solid #767676; font-style: normal;
  font-weight: 700; font-size: 12px; line-height: 16px; text-align: center; }
.green { background: #0aac23; color: #0b0b0b; }
.amber { background: #fbb315; color: #0b0b0b; }
.red { background: #dc3c3d; color: #fff; }
.unknown { color: #0b0b0b;
  background: repeating-linear-gradient(135deg, #e4e4e4 0 5px, #c4c4c4 5px 7px); }
.effect b { font-size: 13px; }
.effect small, .unknown b { background: inherit; }
.unknown b, .unknown small { background: #fff; padding-inline: 3px; }
.effect small { display: block; font-size: 11px; width: fit-content; margin: auto; }
.notes { font-size: 12px; color: #333; }
@page { size: landscape; margin: 10mm; }
@media print { body { padding: 0; } .wide { overflow: visible; } }
"""

LETTERS = {
    Level.GREEN: "G",
    Level.AMBER: "A",
    Level.RED: "R",
    Level.UNKNOWN: "ND",
}
LEVEL_KEY = {
    Level.GREEN: "no impact",
    Level.AMBER: "moderate impact",
    Level.RED: "severe impact",
    Level.UNKNOWN: "no data to rate",
}
LIGHT_FILLS = {
    Light.DAY: "#ffe45c",
    Light.TWILIGHT: "#9a86b8",
    Light.MOONLIGHT: "#cfe6f7",
    Light.NIGHT: "#141414",
    Light.UNKNOWN: "url(#nodata)",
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


def _page(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
        f"<body><main>{body}</main></body></html>"
    )


def _heading(title: str, place: Place, days: Sequence[dt.date], more: str = "") -> str:
    offsets = {
        dt.datetime.combine(day, dt.time(12), place.zone).strftime("%z") for day in days
    }
    names = " / ".join(f"UTC{o[:3]}:{o[3:]}" for o in sorted(offsets))
    return (
        f"<h1>{escape(title)}</h1><p>{escape(place.text)}. All times are local: "
        f"<strong>{escape(place.time_zone)} ({names})</strong>.{more}</p>"
    )


def _sources(rows: Sequence[LightDay | WeatherDay]) -> str:
    keys = dict.fromkeys(key for row in rows for key in row.sources.values())
    return ", ".join(SOURCE_NAMES.get(key, key) for key in keys)


def _clock(when: dt.datetime | None, zone: ZoneInfo) -> str:
    return "none" if when is None else when.astimezone(zone).strftime("%H%M")


# Light chart


LEFT, WIDTH, BAR, ROW = 70, 960, 30, 96  # pixels in the drawing


def light_page(place: Place, nights: list[Night], rows: list[LightDay]) -> str:
    height = ROW * len(nights)
    drawing = "".join(
        f'<g transform="translate(0 {n * ROW})">{_night(night, place.zone)}</g>'
        for n, night in enumerate(nights)
    )
    key = "".join(
        f'<span><svg width="28" height="16"><rect width="28" height="16" '
        f'fill="{LIGHT_FILLS[light]}" stroke="#767676"/></svg>{name}</span>'
        for light, name in LIGHT_KEY.items()
    )
    body = (
        _heading("Light and illumination", place, [night.evening for night in nights])
        + f'<div class="wide"><svg class="nights" viewBox="0 0 1100 {height}" '
        f'role="img" aria-label="Sunlight, twilight, moonlight and darkness from noon '
        f'to noon"><defs><pattern id="nodata" width="7" height="7" '
        'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<rect width="7" height="7" fill="#e4e4e4"/>'
        '<rect width="2" height="7" fill="#a8a8a8"/></pattern></defs>'
        f'{drawing}</svg></div><div class="key">{key}</div>'
        '<p class="notes">BMNT begin morning nautical twilight, SR sunrise, SS sunset, '
        "EENT end evening nautical twilight, MR moonrise, MS moonset. The percentage "
        "is how much of the moon's disc is lit around midnight. It does not allow for "
        f"cloud or terrain. Sources: {escape(_sources(rows))}.</p>"
    )
    return _page("Light and illumination", body)


def _night(night: Night, zone: ZoneInfo) -> str:
    total = night.end - night.start

    def x(when: dt.datetime) -> float:
        return round(LEFT + WIDTH * ((when - night.start) / total), 1)

    top = 34
    parts = []
    hour = night.start
    while hour <= night.end:
        parts.append(
            f'<line x1="{x(hour)}" x2="{x(hour)}" y1="{top - 4}" y2="{top}" '
            f'stroke="#767676"/><text x="{x(hour)}" y="{top - 7}" '
            f'text-anchor="middle">{_clock(hour, zone)}</text>'
        )
        hour += dt.timedelta(hours=2)
    for span in night.spans:
        left, width = x(span.start), round(x(span.end) - x(span.start), 1)
        parts.append(
            f'<rect x="{left}" y="{top}" width="{width}" height="{BAR}" '
            f'fill="{LIGHT_FILLS[span.light]}"><title>{LIGHT_KEY[span.light]} '
            f"{_clock(span.start, zone)}–{_clock(span.end, zone)}</title></rect>"
        )
    moonlit = [span for span in night.spans if span.light == Light.MOONLIGHT]
    if moonlit:
        longest = max(moonlit, key=lambda span: span.end - span.start)
        # In the moonlight, or in the dark beside it when that is too short.
        middle, style = (x(longest.start) + x(longest.end)) / 2, ""
        if x(longest.end) - x(longest.start) < 34:
            after = [s for s in night.spans if s.start == longest.end]
            dark_after = bool(after) and after[0].light == Light.NIGHT
            middle = x(longest.end) + 20 if dark_after else x(longest.start) - 20
            style = ' style="fill:#fff"'
        parts.append(
            f'<text x="{middle:.1f}" y="{top + 20}" text-anchor="middle" '
            f'font-weight="700"{style}>{night.moon_illum_pct}%</text>'
        )
    parts.append(
        f'<rect x="{LEFT}" y="{top}" width="{WIDTH}" height="{BAR}" fill="none" '
        'stroke="#0b0b0b"/>'
    )
    # Two lines below the bar, so that sun and moon labels cannot meet.
    for y, names in (
        (top + BAR + 13, ("sunset", "eent", "bmnt", "sunrise")),
        (top + BAR + 27, ("moonrise", "moonset")),
    ):
        parts += _event_labels(night, names, x, y, zone)
    morning = night.evening + dt.timedelta(days=1)
    for at, day, anchor in ((LEFT - 8, night.evening, "end"), (1038, morning, "start")):
        parts.append(
            f'<text x="{at}" y="{top + 20}" text-anchor="{anchor}" '
            f'font-weight="700">{day:%d %b}</text>'
        )
    return "".join(parts)


EVENT_CODES = {
    "sunset": "SS",
    "eent": "EENT",
    "bmnt": "BMNT",
    "sunrise": "SR",
    "moonrise": "MR",
    "moonset": "MS",
}


def _event_labels(
    night: Night,
    names: tuple[str, ...],
    x: Callable[[dt.datetime], float],
    y: int,
    zone: ZoneInfo,
) -> list[str]:
    """Labels at their times, moved right where they would run together."""
    parts = []
    free_from = float(LEFT)
    for when, name in sorted((night.events[n], n) for n in names if n in night.events):
        text = f"{EVENT_CODES[name]} {_clock(when, zone)}"
        width = 7.6 * len(text)
        start = min(max(x(when) - width / 2, free_from), LEFT + WIDTH - width)
        free_from = start + width + 6
        parts.append(f'<text x="{start:.1f}" y="{y}">{text}</text>')
    if not parts and "moonrise" in names and "eent" in night.events:
        lights = {span.light for span in night.spans}
        text = "moon down throughout"
        if Light.MOONLIGHT in lights:
            text = "moon up throughout"
        elif Light.UNKNOWN in lights:
            text = "moon: no data"
        parts.append(f'<text x="{LEFT}" y="{y}">{text}</text>')
    return parts


# Weather chart


def weather_page(
    place: Place,
    days: list[WeatherDay],
    hours: list[list[WeatherHour]],
    light: list[LightDay],
    thresholds: Thresholds,
) -> str:
    zone, issued = place.zone, days[0].issued
    halves = [half for day in days for half in (day.morning, day.evening)]
    head = "".join(
        f'<th class="day" colspan="2" scope="colgroup">{day.date:%a %d %b %y}</th>'
        for day in days
    )
    times = "".join(
        '<th class="day" scope="col">0000–1200</th><th scope="col">1200–2400</th>'
        for _ in days
    )
    whole = [
        ("Temperature", [_temperature(day) for day in days]),
        ("Sun", [_sun(row, zone) for row in light]),
        ("Moon", [_moon(row, zone) for row in light]),
    ]
    inside = [
        [hour for hour in hours[n // 2] if half.start <= hour.start < half.end]
        for n, half in enumerate(halves)
    ]
    split = [
        ("Wind", _wind),
        ("Visibility", _visibility),
        ("Ceiling", _ceiling),
        ("Precipitation", _precipitation),
    ]
    body = [f'<tr><th class="row" scope="row">Date</th>{head}</tr>']
    body.append(f'<tr><th class="row" scope="row">Period</th>{times}</tr>')
    texts = [_weather_text(*pair) for pair in zip(halves, inside, strict=True)]
    cells = [f"<td{_day_class(n)}>{text}</td>" for n, text in enumerate(texts)]
    body.append(_row("Weather", cells))
    for name, show in split:
        cells = [
            f"<td{_day_class(n)}>{show(half)}</td>" for n, half in enumerate(halves)
        ]
        body.append(_row(name, cells))
    for name, texts in whole:
        cells = [f'<td class="day" colspan="2">{text}</td>' for text in texts]
        body.append(_row(name, cells))
    for system in thresholds.system:
        cells = []
        for n, half in enumerate(halves):
            effect = rate_period(system, inside[n])
            rated_from = without_past(inside[n])[0].start
            cells.append(
                _effect(effect, half, rated_from, issued, zone, first=n % 2 == 0)
            )
        body.append(_row(system.name, cells))
    key = "".join(
        f'<span><i class="{level}">{LETTERS[level]}</i>{name}</span>'
        for level, name in LEVEL_KEY.items()
    )
    omitted = "; ".join(
        f"{system.name}: {', '.join(system.not_assessed)}"
        for system in thresholds.system
        if system.not_assessed
    )
    more = f" Forecast issued <strong>{issued.astimezone(zone):%d %b %H%M}</strong>."
    notes = [
        "Each block is rated by its worst hour. The hours shown are when it is at that "
        "rating, and are left out more than 48 hours after the forecast was issued.",
        "C clouds, H humidity, P precipitation, T temperature, TS thunderstorms, "
        "V visibility, W wind. A question mark means some data was missing, so the "
        "rating could be worse. An asterisk marks a value for only part of the period. "
        '"From 10" marks a rating that starts at 1000, as earlier hours have passed.',
        f"Not assessed: {omitted}." if omitted else "",
        f"Thresholds: {thresholds.source}. Sources: "
        f"{_sources([*days, *light])}. Severe weather that is only a slight chance is "
        "rated amber.",
    ]
    page = (
        _heading(f"{len(days)}-day forecast", place, [day.date for day in days], more)
        + f'<div class="wide"><table>{"".join(body)}</table></div>'
        + f'<div class="key">{key}</div>'
        + "".join(f'<p class="notes">{escape(note)}</p>' for note in notes if note)
    )
    return _page("Weather forecast and effects", page)


def _row(name: str, cells: list[str]) -> str:
    return f'<tr><th class="row" scope="row">{escape(name)}</th>{"".join(cells)}</tr>'


def _day_class(index: int) -> str:
    return ' class="day"' if index % 2 == 0 else ""


def _effect(
    effect: Effect,
    half: WeatherPeriod,
    rated_from: dt.datetime,
    issued: dt.datetime,
    zone: ZoneInfo,
    first: bool,
) -> str:
    letter = LETTERS[effect.level]
    codes = "/".join(effect.codes)
    text = f"{letter}: {escape(codes)}" if codes else letter
    if effect.missing and effect.level != Level.UNKNOWN:
        text += " ?"
    classes = f"effect {effect.level}{' day' if first else ''}"
    spans = "" if half.start >= issued + TIMED else _spans(effect.spans, half, zone)
    if rated_from > half.start and not spans:
        spans = f"from {rated_from.astimezone(zone):%H}"
    small = f"<small>{spans}</small>" if spans else ""
    return f'<td class="{classes}"><b>{text}</b>{small}</td>'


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


def _temperature(day: WeatherDay) -> str:
    def both(name: str, field: str, celsius: float | None) -> str:
        if celsius is None:
            return f"{name} ND"
        text = f"{name} {celsius * 1.8 + 32:.0f}°F / {celsius:.0f}°C"
        return _known(day, field, text)

    return f"{both('High', 'high_c', day.high_c)}<br>{both('Low', 'low_c', day.low_c)}"


def _weather_text(half: WeatherPeriod, hours: list[WeatherHour]) -> str:
    """Each kind of weather at its likeliest, or how much cloud there is."""
    likeliest: dict[tuple[str, str | None], WeatherItem] = {}
    for item in (item for hour in hours for item in hour.weather or []):
        key = (item.kind, item.intensity)
        if key not in likeliest or _likelihood(item) > _likelihood(likeliest[key]):
            likeliest[key] = item
    if likeliest:
        text = "; ".join(i.text.removeprefix("definite ") for i in likeliest.values())
        return _known(half, "weather", escape(text))
    sky = half.sky_cover_pct
    if sky is None:
        return "ND"
    names = ((12, "clear"), (37, "mostly clear"), (62, "partly cloudy"))
    text = next((name for limit, name in names if sky <= limit), None)
    text = text or ("mostly cloudy" if sky <= 87 else "cloudy")
    return _known(half, "sky_cover_pct", text)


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
    arrow = ""
    if half.wind_direction_deg is not None:
        origin = COMPASS[round(half.wind_direction_deg / 45) % 8]
        # The arrow points the way the wind blows, and the letters say where from.
        arrow = (
            '<svg width="18" height="18" viewBox="-9 -9 18 18" aria-hidden="true">'
            '<path d="M0 -8V7M-4 2L0 7L4 2" fill="none" stroke="#0b0b0b" '
            f'stroke-width="2" transform="rotate({half.wind_direction_deg})"/></svg>'
            "<br>"
        )
        text = f"{origin} {text}"
    return arrow + _known(half, "wind_kph", text)


def _visibility(half: WeatherPeriod) -> str:
    if half.visibility_m is None:
        return "ND"
    miles = half.visibility_m / 1609.344
    text = f"{miles:.0f} SM" if miles >= 3 else f"{miles:.1f} SM"
    return _known(half, "visibility_m", text)


def _ceiling(half: WeatherPeriod) -> str:
    if half.ceiling_m is None:
        return _known(half, "ceiling_m", "none")
    return _known(half, "ceiling_m", f"{round(half.ceiling_m / 0.3048, -2):,.0f} ft")


def _precipitation(half: WeatherPeriod) -> str:
    chance = _known(half, "precip_chance_pct", f"{half.precip_chance_pct}%")
    amounts = []
    for field, name, value in (
        ("precip_mm", "water", half.precip_mm),
        ("snow_mm", "snow", half.snow_mm),
    ):
        if value:
            inches = value / 25.4
            text = f"{inches:.2f} in {name}" if inches >= 0.01 else f"trace of {name}"
            amounts.append(_known(half, field, text))
    return "<br>".join([chance, *amounts])


def _sun(row: LightDay, zone: ZoneInfo) -> str:
    return (
        f"BMNT {_clock(row.bmnt, zone)}, SR {_clock(row.sunrise, zone)}<br>"
        f"SS {_clock(row.sunset, zone)}, EENT {_clock(row.eent, zone)}"
    )


def _moon(row: LightDay, zone: ZoneInfo) -> str:
    return (
        f"MR {_clock(row.moonrise, zone)}, MS {_clock(row.moonset, zone)}<br>"
        f"{row.moon_illum_pct}% lit"
    )
