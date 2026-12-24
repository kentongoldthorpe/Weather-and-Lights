"""Weather files that this app and the offline COA Builder share.

docs/exchange-format.md describes them. Change it, this, and COA Builder's
src/adapters/files/weather-csv.js together.
"""

import csv
import datetime as dt
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from io import StringIO
from typing import Any
from zoneinfo import ZoneInfo

from weather_light.core.feels_like import (
    NO_HEAT_INDEX_BELOW,
    NO_WIND_CHILL_ABOVE,
    heat_index,
    wind_chill,
)
from weather_light.core.half_days import (
    BY_HAND,
    EDITED,
    HOUR,
    TYPED,
    day_times,
    make_day,
    summarize_day,
    with_edits,
)
from weather_light.core.models import (
    LightDay,
    WeatherDay,
    WeatherHour,
    WeatherItem,
    WeatherPeriod,
)
from weather_light.core.ports import WeatherSource

MARK = "# weather-light 1"
MAX_CHARACTERS = 200_000
MAX_ROWS = 400  # as in COA Builder
NOTES = 200  # characters, as in COA Builder
HALVES = ("0000-1200", "1200-2400")
HALF_NAMES = (
    {"0000-1200", "00-12", "AM", "1", "0000", "00", "0600", "06", "0600L"},
    {"1200-2400", "12-24", "PM", "2", "1200", "12", "1200-0000", "1800", "18", "1800L"},
)
HALF_DAY_COLUMNS = (
    "date",
    "period",
    "temp_max_c",
    "temp_min_c",
    "wind_kt",
    "gust_kt",
    "wind_dir",
    "vis_km",
    "ceiling_ft",
    "cloud_pct",
    "precip",
    "precip_mm",
    "humidity_pct",
    "dew_c",
    "pressure_inhg",
    "notes",
)
HOUR_COLUMNS = (
    "time",
    "temp_c",
    "feels_like_c",
    "wind_kt",
    "gust_kt",
    "wind_dir",
    "vis_km",
    "ceiling_ft",
    "cloud_pct",
    "humidity_pct",
    "precip_chance_pct",
    "precip_mm",
    "snow_mm",
    "weather",
    "day_high_c",
)
LIGHT_COLUMNS = (
    "date",
    "bmnt",
    "sunrise",
    "sunset",
    "eent",
    "moonrise",
    "moonset",
    "illum_pct",
)
KT, FOOT, MILE, INCH, HPA = 1.852, 0.3048, 1609.344, 25.4, 33.8639


@dataclass(frozen=True)
class Column:
    field: str  # in WeatherPeriod or WeatherHour
    low: float  # allowed, in the units of the field
    high: float
    to_field: Callable[[float], float] = float
    from_field: Callable[[float], float] = float
    digits: int = 1


def _scaled(name: str, low: float, high: float, size: float, digits: int = 1) -> Column:
    return Column(name, low, high, lambda v: v * size, lambda v: v / size, digits)


def _fahrenheit(name: str) -> Column:
    return Column(name, -90, 70, lambda v: (v - 32) / 1.8, lambda v: v * 1.8 + 32, 0)


NUMBERS = {
    "temp_max_c": Column("temp_max_c", -90, 70),
    "temp_max_f": _fahrenheit("temp_max_c"),
    "temp_min_c": Column("temp_min_c", -90, 70),
    "temp_min_f": _fahrenheit("temp_min_c"),
    "wind_kt": _scaled("wind_kph", 0, 463, KT),
    "wind_mph": _scaled("wind_kph", 0, 463, 1.609344),
    "wind_kmh": Column("wind_kph", 0, 463),
    "gust_kt": _scaled("gust_kph", 0, 463, KT),
    "gust_mph": _scaled("gust_kph", 0, 463, 1.609344),
    "gust_kmh": Column("gust_kph", 0, 463),
    "wind_dir": Column("wind_direction_deg", 0, 360, digits=0),
    "vis_km": _scaled("visibility_m", 0, 200_000, 1000, 3),
    "vis_m": Column("visibility_m", 0, 200_000),
    "vis_sm": _scaled("visibility_m", 0, 200_000, MILE, 2),
    "ceiling_ft": _scaled("ceiling_m", 0, 30_480, FOOT, 0),
    "ceiling_m": Column("ceiling_m", 0, 30_480),
    "cloud_pct": Column("sky_cover_pct", 0, 100),
    "cloud_oktas": _scaled("sky_cover_pct", 0, 100, 12.5),
    "precip_mm": Column("precip_mm", 0, 1000),
    "precip_in": _scaled("precip_mm", 0, 1000, INCH, 2),
    "humidity_pct": Column("humidity_pct", 0, 100),
    "dew_c": Column("dew_point_c", -90, 60),
    "dew_f": _fahrenheit("dew_point_c"),
}
HOUR_NUMBERS = {
    "temp_c": Column("temperature_c", -90, 70, digits=2),
    "feels_like_c": Column("feels_like_c", -130, 100, digits=2),
    **{
        name: Column(c.field, c.low, c.high, c.to_field, c.from_field, max(c.digits, 2))
        for name in ("wind_kt", "gust_kt", "wind_dir", "cloud_pct", "humidity_pct")
        for c in (NUMBERS[name],)
    },
    "vis_km": NUMBERS["vis_km"],
    "ceiling_ft": NUMBERS["ceiling_ft"],
    "precip_chance_pct": Column("precip_chance_pct", 0, 100),
    "precip_mm": Column("precip_mm", 0, 1000, digits=4),
    "snow_mm": Column("snow_mm", 0, 10_000, digits=4),
    "day_high_c": Column("day_high_c", -90, 70),
}
PRESSURE = {"pressure_inhg", "pressure_hpa", "pressure_mb"}  # read past, never used
LOWER_IS_WORSE = {"temp_min_c", "visibility_m", "ceiling_m"}

# COA Builder's kinds, the worst first, and what each is called in a forecast.
PRECIPITATION = {
    "thunderstorm": ("thunderstorms",),
    "hail": ("hail",),
    "freezing rain": ("freezing_rain", "freezing_drizzle"),
    "sleet": ("sleet", "ice_pellets"),
    "snow": ("snow", "snow_showers"),
    "rain": ("rain", "rain_showers"),
    "drizzle": ("drizzle",),
}
PRECIPITATION_WORDS = {
    "none": "none",
    "nil": "none",
    **{name: name for name in PRECIPITATION},
    "thunderstorms": "thunderstorm",
    "ts": "thunderstorm",
    "tsra": "thunderstorm",
    "freezingrain": "freezing rain",
    "fzra": "freezing rain",
    "showers": "rain",
}
NO_CEILING = {"unl", "unlimited", "none", "clr", "skc"}
COMPASS: tuple[str, ...] = tuple(
    "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
)
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)"
UNIT = re.compile(
    r"\s*(?:°\s*[CF]?|[CF]|kts?|mph|km/?h|km|m|mm|in|ft|sm|%|in/?hg|hpa|mb|oktas?)$",
    re.IGNORECASE,
)

HalfDay = tuple[dt.date, int]  # 0 for the morning, 1 for the evening
Values = dict[str, Any]  # fields of a WeatherPeriod


class WeatherFileError(ValueError):
    """What is wrong with a file, one line for each problem."""

    def __init__(self, *problems: str):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class WeatherFile:
    """What a file holds, which is hours or half days."""

    about: dict[str, str]  # place, days and source, from the comment line
    hours: dict[dt.datetime, WeatherHour] = field(default_factory=dict)
    highs: dict[dt.date, float | None] = field(default_factory=dict)  # published
    half_days: dict[HalfDay, Values] = field(default_factory=dict)
    by_hand: dict[HalfDay, set[str]] = field(default_factory=dict)

    @property
    def dates(self) -> list[dt.date]:
        if self.half_days:
            return sorted({date for date, _ in self.half_days})
        return sorted(self.highs)

    @property
    def source(self) -> str:
        source = self.about.get("source", "")
        return source if source in ("nws", TYPED) else "file"

    @property
    def issued(self) -> dt.datetime | None:
        try:
            issued = dt.datetime.fromisoformat(self.about.get("issued", ""))
        except ValueError:
            return None
        return issued if issued.tzinfo else None


class FileWeatherSource:
    """Weather from an opened file, or from values typed in."""

    def __init__(self, file: WeatherFile):
        self.file = file

    def get_weather(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[WeatherDay]:
        zone = ZoneInfo(time_zone)
        dates = [start + dt.timedelta(days=offset) for offset in range(days)]
        if self.file.half_days:
            return [self._from_halves(lat, lon, zone, day) for day in dates]
        return [
            summarize_day(
                day,
                lat,
                lon,
                zone,
                self.get_hours(lat, lon, time_zone, day),
                self.file.issued,
                self.file.highs.get(day),
            )
            for day in dates
        ]

    def get_hours(
        self, lat: float, lon: float, time_zone: str, day: dt.date
    ) -> list[WeatherHour]:
        midnight, _, next_midnight = day_times(day, ZoneInfo(time_zone))
        count = round((next_midnight - midnight) / HOUR)
        times = [midnight + n * HOUR for n in range(count)]
        return [self.file.hours.get(time) or WeatherHour(start=time) for time in times]

    def _from_halves(
        self, lat: float, lon: float, zone: ZoneInfo, day: dt.date
    ) -> WeatherDay:
        times = day_times(day, zone)
        halves = []
        for n in range(2):
            values = self.file.half_days.get((day, n), {})
            changed = self.file.by_hand.get((day, n), set())
            sources = {
                name: EDITED if name in changed else self.file.source
                for name in values
                if name != "notes"
            }
            halves.append(
                WeatherPeriod(
                    start=times[n],
                    end=times[n + 1],
                    **values,
                    sources=sources,
                    partial=[],
                )
            )
        return make_day(day, lat, lon, self.file.issued, halves[0], halves[1])


@dataclass(frozen=True)
class EditedWeatherSource:
    """Another source's weather with values set by hand. Its hours stay as they were."""

    original: WeatherSource
    edits: Mapping[HalfDay, Mapping[str, Any]]

    def get_weather(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[WeatherDay]:
        return [
            with_edits(
                day,
                (self.edits.get((day.date, 0), {}), self.edits.get((day.date, 1), {})),
            )
            for day in self.original.get_weather(lat, lon, time_zone, start, days)
        ]

    def get_hours(
        self, lat: float, lon: float, time_zone: str, day: dt.date
    ) -> list[WeatherHour]:
        return self.original.get_hours(lat, lon, time_zone, day)


# Reading


def read_weather_file(text: str) -> WeatherFile:
    """Raises WeatherFileError with everything found to be wrong."""
    if len(text) > MAX_CHARACTERS:
        raise WeatherFileError("The file is too large to be a forecast")
    about, body, skipped = _split_comments(text.removeprefix("\ufeff"))
    try:
        rows = [
            (skipped + reader.line_num, [cell.strip() for cell in row])
            for reader in (csv.reader(StringIO(body, newline=""), strict=True),)
            for row in reader
            if any(cell.strip() for cell in row)
        ]
    except csv.Error as error:
        raise WeatherFileError(f"The file is not a CSV file: {error}") from error
    if not rows:
        raise WeatherFileError("The file is empty")
    header = [name.lower() for name in rows[0][1]]
    while header and not header[-1]:  # spreadsheets can add empty columns
        header.pop()
    if "time" in header:
        reading = _read_hours
        known = {"time", "weather", *HOUR_NUMBERS}
    elif "period" in header:
        reading = _read_half_days
        known = {"date", "period", "precip", "notes", *NUMBERS, *PRESSURE}
    elif {"bmnt", "sunrise", "illum_pct"} & set(header):
        raise WeatherFileError(
            "This is a light file. Light is worked out from the place and date, so "
            "there is no need to open one"
        )
    else:
        raise WeatherFileError(
            "Row 1 needs a time column (hourly) or date and period columns (half days)"
        )
    problems = [
        f"Column {name or '?'} is not known" for name in header if name not in known
    ]
    problems += [
        f"Column {n} is there twice" for n in set(header) if header.count(n) > 1
    ]
    if reading is _read_half_days:
        if "date" not in header:
            problems.append("The date column is missing")
        fields = [NUMBERS[name].field for name in header if name in NUMBERS]
        for name in sorted({f for f in fields if fields.count(f) > 1}):
            problems.append(f"Two columns give {name}. Use one unit for each value")
    if len(rows) - 1 > MAX_ROWS:
        problems.append(f"There are more than {MAX_ROWS} rows")
    if len(rows) == 1:
        problems.append("There are no rows after the header")
    if problems:
        raise WeatherFileError(*problems)
    named = []
    for line, cells in rows[1:]:
        if any(cells[len(header) :]):
            problems.append(f"Row {line} has more cells than the header")
        padded = cells + [""] * len(header)
        named.append((line, dict(zip(header, map(_unguard, padded), strict=False))))
    if problems:
        raise WeatherFileError(*problems)
    return reading(about, named)


def _split_comments(text: str) -> tuple[dict[str, str], str, int]:
    about: dict[str, str] = {}
    skipped = 0
    while text.startswith(("#", '"#')):
        line, _, text = text.partition("\n")
        skipped += 1
        line = line.strip().rstrip(",").strip('"')  # as a spreadsheet leaves it
        if line.startswith(MARK):
            for part in line.split(";")[1:]:
                name, _, value = part.partition("=")
                about[name.strip()] = value.strip()
    return about, text, skipped


Rows = list[tuple[int, dict[str, str]]]


def _read_hours(about: dict[str, str], rows: Rows) -> WeatherFile:
    problems: list[str] = []
    hours: dict[dt.datetime, WeatherHour] = {}
    highs: dict[dt.date, float | None] = {}
    source = WeatherFile(about).source
    for line, cells in rows:
        try:
            local = dt.datetime.fromisoformat(cells["time"])
        except ValueError:
            local = None
        if local is None or local.tzinfo is None:
            problems.append(
                f"Row {line}, time: use a time with its UTC offset, such as "
                "2026-12-24T13:00-07:00"
            )
            continue
        start = local.astimezone(dt.UTC)
        if start in hours:
            problems.append(f"Row {line}, time: this hour is there twice")
        values: Values = {}
        for name, column in HOUR_NUMBERS.items():
            _read_number(line, name, cells.get(name, ""), column, values, problems)
        high = values.pop("day_high_c", None)
        date = local.date()
        highs[date] = high if high is not None else highs.get(date)
        _set_feels_like(values, calculate="feels_like_c" not in cells)
        if weather := cells.get("weather", ""):
            texts = [] if weather.lower() == "none" else weather.split(";")
            values["weather"] = [WeatherItem.from_text(t) for t in texts if t.strip()]
        sources = dict.fromkeys(values, source)
        hours[start] = WeatherHour(start=start, **values, sources=sources)
    if problems:
        raise WeatherFileError(*problems)
    return WeatherFile(about, hours, highs)


def _set_feels_like(values: Values, calculate: bool) -> None:
    """One column is enough, as no temperature has a heat index and a wind chill."""
    feels, temperature = values.pop("feels_like_c", None), values.get("temperature_c")
    if temperature is None:
        return
    hot = temperature >= NO_HEAT_INDEX_BELOW
    cold = temperature <= NO_WIND_CHILL_ABOVE
    for name, matters in (("heat_index_c", hot), ("wind_chill_c", cold)):
        if not matters:
            values[name] = temperature
        elif feels is not None:
            values[name] = feels
    if calculate:
        humidity, wind = values.get("humidity_pct"), values.get("wind_kph")
        if hot and humidity is not None:
            values["heat_index_c"] = heat_index(temperature, humidity)
        if cold and wind is not None:
            values["wind_chill_c"] = wind_chill(temperature, wind)


def _read_half_days(about: dict[str, str], rows: Rows) -> WeatherFile:
    problems: list[str] = []
    half_days: dict[HalfDay, Values] = {}
    for line, cells in rows:
        date, half = _read_date(cells["date"]), _read_half(cells["period"])
        if date is None:
            problems.append(f"Row {line}, date: use a date such as 2026-12-24")
        if half is None:
            problems.append(f"Row {line}, period: use {' or '.join(HALVES)}")
        if date is None or half is None:
            continue
        if (date, half) in half_days:
            problems.append(f"Row {line}: this half day is there twice")
        half_days[date, half] = _read_values(line, cells, problems)
    if problems:
        raise WeatherFileError(*problems)
    return WeatherFile(about, half_days=half_days, by_hand=_read_marks(about))


def _read_values(line: int, cells: Mapping[str, str], problems: list[str]) -> Values:
    values: Values = {}
    for name, cell in cells.items():
        if name in NUMBERS:
            _read_number(line, name, cell, NUMBERS[name], values, problems)
    if precipitation := cells.get("precip", "").lower():
        word = PRECIPITATION_WORDS.get(precipitation)
        if word is None:
            names = ", ".join(["none", *PRECIPITATION])
            problems.append(f"Row {line}, precip: use one of {names}")
        else:
            values["weather"] = [] if word == "none" else [_forecast_word(word)]
    if notes := cells.get("notes"):
        values["notes"] = notes[:NOTES]
    problems += [f"Row {line}: {text}" for text in _conflicts(values)]
    return values


def _conflicts(values: Mapping[str, Any]) -> list[str]:
    """What COA Builder refuses too."""
    found = []
    low, high = values.get("temp_min_c"), values.get("temp_max_c")
    if low is not None and high is not None and low > high + 0.01:
        found.append("the lowest temperature is above the highest")
    wind, gust = values.get("wind_kph"), values.get("gust_kph")
    if wind is not None and gust is not None and gust < wind - 0.01:
        found.append("the gusts are below the wind speed")
    return found


def _forecast_word(precipitation: str) -> str:
    return PRECIPITATION[precipitation][0].replace("_", " ")


def _read_number(
    line: int,
    name: str,
    cell: str,
    column: Column,
    values: Values,
    problems: list[str],
) -> None:
    if not cell:
        return
    if column.field == "ceiling_m" and cell.lower() in NO_CEILING:
        values[column.field] = None
        return
    number = _number(cell, column.field)
    if number is None:
        problems.append(f"Row {line}, {name}: {cell[:40]!r} is not a number")
        return
    if column.field == "ceiling_m" and column.to_field(number) >= column.high:
        values[column.field] = None  # COA Builder's 100000 ft is no ceiling
        return
    value = column.to_field(number)
    if not column.low <= value <= column.high:
        low, high = (column.from_field(limit) for limit in (column.low, column.high))
        problems.append(f"Row {line}, {name}: use {low:.0f} to {high:.0f}")
        return
    values[column.field] = (
        round(value) % 360 if column.field == "wind_direction_deg" else value
    )


def _number(cell: str, name: str) -> float | None:
    """A number as weather pages show it: with a unit, as a range, or as a word."""
    if name == "precip_mm" and cell.lower() in ("trace", "tr"):
        return 0
    if name == "wind_direction_deg" and cell.upper() in COMPASS:
        return COMPASS.index(cell.upper()) * 22.5
    cell = UNIT.sub("", cell).strip()
    match = re.fullmatch(
        rf"({NUMBER})(?:\s*(?:-|–|to)\s*(\d+(?:\.\d+)?))?", cell, re.IGNORECASE
    )
    if match is None:
        return None
    ends = [float(end) for end in match.groups() if end is not None]
    return min(ends) if name in LOWER_IS_WORSE else max(ends)  # the worst of a range


def _read_date(text: str) -> dt.date | None:
    text = text.strip().upper()
    if match := re.fullmatch(r"(\d{1,2})\s*([A-Z]{3})\s*(?:20)?(\d{2})", text):
        text = " ".join(match.groups())
        shape = "%d %b %y"
    else:
        shape = "%Y-%m-%d"
    try:
        return dt.datetime.strptime(text, shape).date()
    except ValueError:
        return None


def _read_half(text: str) -> int | None:
    text = re.sub(r"[\sZ]", "", text.upper())
    return next((n for n, names in enumerate(HALF_NAMES) if text in names), None)


def _read_marks(about: Mapping[str, str]) -> dict[HalfDay, set[str]]:
    """Which values were edited, from 2026-12-24/0000-1200/wind_kt+vis_km."""
    marks: dict[HalfDay, set[str]] = {}
    for part in about.get("edited", "").split():
        date_text, _, rest = part.partition("/")
        half_text, _, names = rest.partition("/")
        date, half = _read_date(date_text), _read_half(half_text)
        if date is None or half is None:
            continue
        fields = {
            "weather" if name == "precip" else NUMBERS[name].field
            for name in names.split("+")
            if name == "precip" or name in NUMBERS
        }
        marks[date, half] = fields
    return marks


def _unguard(cell: str) -> str:
    return cell[1:] if re.match(r"'[=+\-@\t\r]", cell) else cell


# Values typed in on the page, in the units of the chart


EDIT_COLUMNS = {
    "precip": "Precipitation type",
    "wind_kt": "Wind, kt",
    "gust_kt": "Gusts, kt",
    "wind_dir": "Wind from",
    "vis_sm": "Visibility, SM",
    "ceiling_ft": "Ceiling, ft",
    "cloud_pct": "Cloud, %",
    "precip_in": "Water, in",
    "temp_max_f": "High, °F",
    "temp_min_f": "Low, °F",
    "humidity_pct": "Humidity, %",
}


def read_edits(
    cells: Mapping[tuple[dt.date, int, str], str], original: Iterable[WeatherDay]
) -> dict[HalfDay, Values]:
    """Cells that differ from the original. Raises WeatherFileError."""
    problems: list[str] = []
    edits: dict[HalfDay, Values] = {}
    for day in original:
        for n, half in enumerate((day.morning, day.evening)):
            found: list[str] = []
            typed = {
                name: cells[day.date, n, name].strip()
                for name in EDIT_COLUMNS
                if cells.get((day.date, n, name), "").strip()
            }
            same = {
                name for name, cell in typed.items() if cell == as_typed(half, name)
            }
            changes = _read_values(0, _without(typed, same), found)
            if not found and changes:
                known = {name: getattr(half, name) for name in changes.keys() | GROUPS}
                if "wind_kph" in changes and "gust_kph" not in changes:
                    known["gust_kph"] = None  # a stronger wind can pass the old gusts
                found += _conflicts({**known, **changes})
            when = f"{day.date:%a %d %b} {HALVES[n]}"
            for text in found:
                text = re.sub(r"^Row 0(, |: )", "", text)
                name, _, rest = text.partition(": ")
                problems.append(
                    f"{when}, {EDIT_COLUMNS.get(name, name)}: {rest}".rstrip(": ")
                )
            if changes:
                edits[day.date, n] = changes
    if problems:
        raise WeatherFileError(*problems)
    return edits


GROUPS = {"temp_max_c", "temp_min_c", "wind_kph", "gust_kph"}


def _without(cells: Mapping[str, str], names: set[str]) -> dict[str, str]:
    return {name: cell for name, cell in cells.items() if name not in names}


def as_typed(half: WeatherPeriod, name: str) -> str:
    """A value as it would be typed in, or nothing if there is none."""
    if name == "precip":
        return "" if half.weather is None else worst_precipitation(half.weather)
    if name == "wind_dir" and half.wind_direction_deg is not None:
        return COMPASS[round(half.wind_direction_deg / 22.5) % 16]
    return _cell(NUMBERS[name], half)


# Writing


def write_hours(
    about: Mapping[str, Any], days: Sequence[WeatherDay], hours: Iterable[WeatherHour]
) -> str:
    """Hours for the given days, which need one more than the chart shows."""
    highs = {day.date: day.high_c for day in days}
    zone = ZoneInfo(about["time_zone"])
    rows = []
    for hour in hours:
        local = hour.start.astimezone(zone)
        row: dict[str, Any] = {
            name: _cell(column, hour)
            for name, column in HOUR_NUMBERS.items()
            if column.field in WeatherHour.model_fields
        }
        row["time"] = local.isoformat(timespec="minutes")
        temperature = hour.temperature_c
        if temperature is not None:
            hot = temperature >= NO_HEAT_INDEX_BELOW
            feels = hour.heat_index_c if hot else hour.wind_chill_c
            row["feels_like_c"] = "" if feels is None else f"{feels:.2f}"
        if hour.weather is not None:
            row["weather"] = "; ".join(item.text for item in hour.weather) or "none"
        high = highs.get(local.date())
        row["day_high_c"] = "" if high is None else high
        rows.append(row)
    source = next((s for day in days for s in day.sources.values()), "file")
    issued = days[0].issued
    return _write(HOUR_COLUMNS, rows, about, "hourly", source, issued)


def write_half_days(about: Mapping[str, Any], days: Sequence[WeatherDay]) -> str:
    """The values shown, with any set by hand in place of the originals."""
    rows, marks = [], []
    found = [
        source
        for day in days
        for half in (day.morning, day.evening)
        for source in half.sources.values()
    ]
    source = next((s for s in found if s not in BY_HAND), TYPED)
    for day in days:
        for name, half in zip(HALVES, (day.morning, day.evening), strict=True):
            row: dict[str, Any] = {
                name: _cell(column, half)
                for name, column in NUMBERS.items()
                if name in HALF_DAY_COLUMNS
            }
            if half.gust_kph is not None and half.gust_kph < (half.wind_kph or 0):
                row["gust_kt"] = row["wind_kt"]  # COA Builder refuses lower gusts
            row |= {"date": day.date.isoformat(), "period": name}
            if half.weather is not None:
                row["precip"] = worst_precipitation(half.weather)
                row["notes"] = "; ".join(half.weather)
            row["notes"] = _guard((half.notes or row.get("notes", ""))[:NOTES])
            rows.append(row)
            hand = BY_HAND if source != TYPED else {EDITED}
            changed = [
                column
                for column in HALF_DAY_COLUMNS
                if column == "precip" or column in NUMBERS
                if half.sources.get(
                    "weather" if column == "precip" else NUMBERS[column].field
                )
                in hand
            ]
            if changed:
                marks.append(f"{day.date}/{name}/{'+'.join(changed)}")
    extra = {"edited": " ".join(marks)} if marks else {}
    about = {**about, **extra}
    return _write(HALF_DAY_COLUMNS, rows, about, "half-day", source, days[0].issued)


def write_blank(about: Mapping[str, Any], start: dt.date, days: int) -> str:
    """Half days without values, to type them in."""
    rows: list[dict[str, Any]] = [
        {"date": (start + dt.timedelta(days=n)).isoformat(), "period": half}
        for n in range(days)
        for half in HALVES
    ]
    return _write(HALF_DAY_COLUMNS, rows, about, "half-day", TYPED, None)


def write_light(about: Mapping[str, Any], rows: Iterable[LightDay]) -> str:
    zone = ZoneInfo(about["time_zone"])

    def clock(when: dt.datetime | None) -> str:
        return "" if when is None else f"{when.astimezone(zone):%H%M}"

    cells: list[dict[str, Any]] = [
        {
            "date": row.date.isoformat(),
            **{name: clock(getattr(row, name)) for name in LIGHT_COLUMNS[1:-1]},
            "illum_pct": row.moon_illum_pct,
        }
        for row in rows
    ]
    return _write(LIGHT_COLUMNS, cells, about, "light", "", None)


def worst_precipitation(weather: Iterable[str]) -> str:
    kinds = {WeatherItem.from_text(text).kind for text in weather}
    worst = (name for name, words in PRECIPITATION.items() if kinds & set(words))
    return next(worst, "none")


def _cell(column: Column, item: WeatherPeriod | WeatherHour) -> str:
    if column.field not in item.sources:
        return ""
    value = getattr(item, column.field)
    if value is None:
        return "UNL" if column.field == "ceiling_m" else ""
    text = f"{column.from_field(value):.{column.digits}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text == "-0" else text


def _guard(text: str) -> str:
    """Keeps a spreadsheet from running text as a formula."""
    return f"'{text}" if re.match(r"[=+\-@\t\r]", text) else text


def _write(
    columns: Sequence[str],
    rows: Iterable[Mapping[str, Any]],
    about: Mapping[str, Any],
    kind: str,
    source: str,
    issued: dt.datetime | None,
) -> str:
    details = {"kind": kind, **about}
    if source:
        details["source"] = source
    if issued is not None:
        details["issued"] = issued.isoformat()
    file = StringIO(newline="")
    file.write("; ".join([MARK, *(f"{k}={v}" for k, v in details.items())]) + "\r\n")
    writer = csv.DictWriter(file, columns, restval="")
    writer.writeheader()
    writer.writerows(rows)
    return file.getvalue()
