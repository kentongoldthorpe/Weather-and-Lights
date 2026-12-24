"""The page where people ask for charts, and the PowerPoint version of them."""

import datetime as dt
import hashlib
import os
import re
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile
from starlette.types import Scope

from weather_light.adapters import chart_data, method
from weather_light.adapters.chart_data import LightChart, Place, WeatherChart
from weather_light.adapters.crossover import estimate_crossover
from weather_light.adapters.slides import make_slides
from weather_light.adapters.sources import (
    Latitude,
    Longitude,
    TimeZone,
    light_source,
    thresholds,
    weather_source,
)
from weather_light.adapters.weather_files import (
    EDIT_COLUMNS,
    HALVES,
    MAX_CHARACTERS,
    PRECIPITATION,
    EditedWeatherSource,
    FileWeatherSource,
    WeatherFile,
    WeatherFileError,
    as_typed,
    read_edits,
    read_weather_file,
    write_blank,
    write_half_days,
    write_hours,
    write_light,
)
from weather_light.core.effects import Thresholds
from weather_light.core.half_days import has_hours
from weather_light.core.models import LightDay, WeatherDay, WeatherHour, WeatherPeriod
from weather_light.core.ports import LightSource, WeatherSource, WeatherSourceError
from weather_light.core.timeline import MARGIN, nights

FOLDER = Path(__file__).parent.parent / "web"
MAX_DAYS = 7
KEEP = "public, max-age=31536000, immutable"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
LABELS = {
    "lat": "Latitude",
    "lon": "Longitude",
    "time_zone": "Time zone",
    "start": "First day",
    "days": "Days",
}

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(FOLDER / "templates")
templates.env.trim_blocks = templates.env.lstrip_blocks = True


def _static(name: str) -> str:
    """An address that changes with the file, so browsers can keep each version."""
    return f"/static/{name}?v={file_version(FOLDER / 'static' / name)}"


def file_version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


class StaticFilesToKeep(StaticFiles):
    """Lets browsers keep a file for a year if they asked for its current version."""

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        asked = parse_qs(scope["query_string"].decode("latin-1")).get("v")
        current = asked == [file_version(Path(full_path))]
        response.headers["Cache-Control"] = KEEP if current else "no-cache"
        return response


class ChartRequest(BaseModel):
    lat: Latitude
    lon: Longitude
    time_zone: TimeZone
    start: dt.date
    days: Annotated[int, Field(ge=1, le=MAX_DAYS)] = 5

    @property
    def about(self) -> dict[str, object]:
        """For the first line of a file."""
        return self.model_dump()


Cells = dict[tuple[dt.date, int, str], str]
Edits = dict[tuple[dt.date, int], dict[str, object]]


@dataclass(frozen=True)
class Charts:
    light: LightChart
    weather: WeatherChart | None
    problem: str = ""  # why there is no weather
    data: "Data | None" = None


@dataclass(frozen=True)
class Data:
    """What the weather chart is from, for files and for editing."""

    wanted: ChartRequest
    original: list[WeatherDay]  # and the day after the last on the chart
    days: list[WeatherDay]  # as shown, so with any edits
    hours: list[WeatherHour]
    light: list[LightDay]

    @property
    def is_hourly(self) -> bool:
        return has_hours(self.hours)

    @property
    def hourly_file(self) -> str:
        return write_hours(self.wanted.about, self.original, self.hours)

    @property
    def half_day_file(self) -> str:
        return write_half_days(self.wanted.about, self.days)

    @property
    def light_file(self) -> str:
        return write_light(self.wanted.about, self.light)


@dataclass(frozen=True)
class ChartMaker:
    light: Annotated[LightSource, Depends(light_source)]
    weather: Annotated[WeatherSource, Depends(weather_source)]
    limits: Annotated[Thresholds, Depends(thresholds)]

    def make(
        self,
        wanted: ChartRequest,
        opened: WeatherSource | None = None,
        edits: Edits | None = None,
    ) -> Charts:
        original = opened or self.weather
        source = EditedWeatherSource(original, edits) if edits else original
        where = (wanted.lat, wanted.lon, wanted.time_zone)
        place = Place(*where)
        # A night ends on the next date, and the chart needs the days around it.
        first = wanted.start - dt.timedelta(days=MARGIN)
        with ThreadPoolExecutor(1) as pool:  # both services at once
            forecast = pool.submit(
                original.get_weather, *where, wanted.start, wanted.days + 1
            )
            rows = self.light.get_light(*where, first, wanted.days + 1 + 2 * MARGIN)
        light = chart_data.light_chart(place, nights(rows, place.zone), rows)
        try:
            before = forecast.result()
            days = source.get_weather(*where, wanted.start, wanted.days)
            # An evening's crossover can be after midnight, so it needs one more day.
            hours = [source.get_hours(*where, day.date) for day in before]
        except WeatherSourceError as error:
            return Charts(light, None, str(error))
        dates = rows[MARGIN : MARGIN + wanted.days]
        crossover = estimate_crossover(place, [day.date for day in days], hours)
        weather = chart_data.weather_chart(
            place,
            days,
            hours[:-1],
            dates,
            self.limits,
            crossover,
            before[:-1],
        )
        every_hour = [hour for day in hours for hour in day]
        data = Data(wanted, before, days, every_hour, dates)
        return Charts(light, weather, data=data)


Maker = Annotated[ChartMaker, Depends()]


@cache
def _time_zones() -> list[str]:
    """Names such as America/Boise, without the older aliases."""
    skipped = ("Etc/", "SystemV/", "US/", "posix/", "right/")
    names = available_timezones()
    return ["UTC", *sorted(n for n in names if "/" in n and not n.startswith(skipped))]


@dataclass(frozen=True)
class Page:
    """What was sent, and what to show for it."""

    values: Mapping[str, str]
    charts: Charts | None = None
    errors: Sequence[str] = ()
    original: str = ""  # the file that edits are for
    cells: Cells = field(default_factory=dict)  # edits, as typed
    message: str = ""


def _page(request: Request, page: Page) -> HTMLResponse:
    values = {"start": dt.date.today().isoformat(), "days": "5", **page.values}
    context = {
        "page": page,
        "values": values,
        "charts": page.charts,
        "errors": page.errors,
        "time_zones": _time_zones(),
        "max_days": MAX_DAYS,
        "drawing": chart_data,
        "method": method,
        "static": _static,
        "level_key": chart_data.LEVEL_KEY,
        "level_letters": chart_data.LETTERS,
        "light_key": chart_data.LIGHT_KEY,
        "edit_rows": _edit_rows(page),
        "precipitation": ["none", *PRECIPITATION],
    }
    status = 422 if page.errors else 200
    return templates.TemplateResponse(request, "index.html", context, status)


@dataclass(frozen=True)
class EditCell:
    name: str
    label: str
    typed: str
    original: str


def _edit_rows(page: Page) -> list[tuple[str, list[EditCell]]]:
    data = page.charts.data if page.charts else None
    if data is None:
        return []
    halves: list[tuple[dt.date, int, WeatherPeriod]] = [
        (day.date, n, half)
        for day in data.original[:-1]
        for n, half in enumerate((day.morning, day.evening))
    ]
    return [
        (
            label,
            [
                EditCell(
                    f"edit/{date}/{n}/{column}",
                    f"{label}, {date:%a %d %b} {HALVES[n]}",
                    page.cells.get((date, n, column), ""),
                    as_typed(half, column),
                )
                for date, n, half in halves
            ],
        )
        for column, label in EDIT_COLUMNS.items()
    ]


def _errors(error: ValidationError) -> list[str]:
    found = []
    for item in error.errors():
        name = str(item["loc"][0])
        message = item["msg"].removeprefix("Value error, ")
        found.append(f"{LABELS.get(name, name)}: {message}")
    return found


# The forecast, from an address that can be saved


@router.get("/")
def home(request: Request, maker: Maker) -> HTMLResponse:
    values = dict(request.query_params)
    if not values:
        return _page(request, Page(values))
    try:
        wanted = ChartRequest.model_validate(values)
    except ValidationError as error:
        return _page(request, Page(values, errors=_errors(error)))
    charts = maker.make(wanted)
    original = charts.data.hourly_file if charts.data else ""
    return _page(request, Page(values, charts, original=original))


@router.get("/slides")
def slides(request: Request, maker: Maker) -> Response:
    values = dict(request.query_params)
    try:
        wanted = ChartRequest.model_validate(values)
    except ValidationError as error:
        return _page(request, Page(values, errors=_errors(error)))
    return _slides(maker.make(wanted), wanted)


def _slides(charts: Charts, wanted: ChartRequest) -> Response:
    slides = make_slides(charts.light, charts.weather)
    return _download(slides, PPTX, f"weather-light-{wanted.start}.pptx")


def _download(content: bytes | str, kind: str, name: str) -> Response:
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(content, media_type=kind, headers=headers)


# Weather from a file or typed in, and edits. Nothing is kept here: the page holds the
# original and the edits, and sends both each time.


@dataclass(frozen=True)
class Sent:
    values: dict[str, str]  # the place and days
    original: str
    cells: Cells
    confirmed: bool
    problem: str = ""


async def _sent(request: Request) -> Sent:
    async with request.form(max_files=1, max_fields=400) as form:
        items = form.multi_items()
        texts = {name: value for name, value in items if isinstance(value, str)}
        original, problem = texts.get("original", ""), ""
        file = form.get("file")
        if isinstance(file, UploadFile) and file.filename:
            content = await file.read(MAX_CHARACTERS + 1)
            try:
                original = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                problem = "This is not a CSV file. In Excel, save it as CSV UTF-8"
        cells: Cells = {}
        for name, value in texts.items():
            match = re.fullmatch(r"edit/(\d{4}-\d\d-\d\d)/([01])/(\w+)", name)
            if match and match[3] in EDIT_COLUMNS and value.strip():
                try:
                    date = dt.date.fromisoformat(match[1])
                except ValueError:
                    continue
                cells[date, int(match[2]), match[3]] = value.strip()[:40]
        if texts.get("remove"):
            cells = {}
        values = {name: texts[name] for name in LABELS if texts.get(name)}
        confirmed = ("confirmed", "yes") in items
        return Sent(values, original, cells, confirmed, problem)


Posted = Annotated[Sent, Depends(_sent)]


class NotShown(Exception):
    """Something to correct first, on a page that keeps what was typed."""

    def __init__(self, page: Page):
        self.page = page


@dataclass(frozen=True)
class Opened:
    page: Page
    charts: Charts
    data: Data


def _open(maker: ChartMaker, sent: Sent, confirmed: bool) -> Opened:
    """The charts for an opened file with any edits, or raises NotShown."""
    if sent.problem or not sent.original:
        problem = sent.problem or "Choose a file first"
        raise NotShown(Page(sent.values, errors=[problem]))
    try:
        file = read_weather_file(sent.original)
    except WeatherFileError as error:
        raise NotShown(Page(sent.values, errors=error.problems[:20])) from error
    values, cut = _place_and_days(file, sent.values)
    try:
        wanted = ChartRequest.model_validate(values)
    except ValidationError as error:
        errors = _errors(error)
        if not {"lat", "lon", "time_zone"} <= values.keys():
            errors = [
                "This file does not say where it is for. Fill in the latitude, "
                "longitude and time zone, then open it again"
            ]
        raise NotShown(Page(values, errors=errors)) from error
    source = FileWeatherSource(file)
    charts = maker.make(wanted, source)
    message = _message(file, cut)
    page = Page(values, charts, (), sent.original, sent.cells, message)
    if charts.data is None:  # not for a file, which always has an answer
        raise NotShown(page)
    if not sent.cells:
        return Opened(page, charts, charts.data)
    original = charts.data.original[:-1]
    try:
        edits = read_edits(sent.cells, original)
    except WeatherFileError as error:
        raise NotShown(_with_errors(page, error.problems)) from error
    if not confirmed and _replaces(edits, original):
        raise NotShown(_with_errors(page, [CONFIRM]))
    charts = maker.make(wanted, source, edits)
    if charts.data is None:
        raise NotShown(page)
    page = Page(values, charts, (), sent.original, sent.cells, message)
    return Opened(page, charts, charts.data)


CONFIRM = (
    "Your edits will be shown as authoritative over the original. Confirm that below, "
    "then apply them again. The charts still show the original"
)


def _with_errors(page: Page, errors: Sequence[str]) -> Page:
    return Page(
        page.values, page.charts, errors, page.original, page.cells, page.message
    )


def _replaces(edits: Edits, original: Sequence[WeatherDay]) -> bool:
    """Whether any edit is in place of a value, and not where there was none."""
    halves = {
        (day.date, n): half
        for day in original
        for n, half in enumerate((day.morning, day.evening))
    }
    return any(halves[key].sources.keys() & edits[key].keys() for key in edits)


def _place_and_days(
    file: WeatherFile, sent: Mapping[str, str]
) -> tuple[dict[str, str], bool]:
    """What the file says comes first. Also whether it has more days than fit."""
    values = {**sent, **{k: v for k, v in file.about.items() if k in LABELS}}
    if file.hours and {"start", "days"} <= file.about.keys():
        return values, False
    first, last = file.dates[0], file.dates[-1]
    days = (last - first).days + 1
    values |= {"start": first.isoformat(), "days": str(min(days, MAX_DAYS))}
    return values, days > MAX_DAYS


def _message(file: WeatherFile, cut: bool) -> str:
    if file.source == "typed":
        text = "This weather was typed in."
    elif file.source == "nws":
        text = "This is a saved forecast, not a new one."
    else:
        text = "This weather is from a file."
    return text + (f" Only the first {MAX_DAYS} days are shown." if cut else "")


def not_shown(request: Request, error: Exception) -> Response:
    if not isinstance(error, NotShown):
        raise error
    return _page(request, error.page)


@router.post("/open")
def open_file(request: Request, sent: Posted, maker: Maker) -> HTMLResponse:
    """Opens a file, or shows the page again with edits."""
    return _page(request, _open(maker, sent, sent.confirmed).page)


@router.post("/type")
def type_in(request: Request, sent: Posted, maker: Maker) -> HTMLResponse:
    try:
        wanted = ChartRequest.model_validate(sent.values)
    except ValidationError as error:
        raise NotShown(Page(sent.values, errors=_errors(error))) from error
    blank = write_blank(wanted.about, wanted.start, wanted.days)
    return _page(request, _open(maker, Sent(sent.values, blank, {}, True), True).page)


@router.post("/open/slides")
def opened_slides(sent: Posted, maker: Maker) -> Response:
    opened = _open(maker, sent, sent.confirmed)
    return _slides(opened.charts, opened.data.wanted)


@router.post("/open/{kind}.csv")
def opened_file(
    kind: Literal["hourly", "half-day", "light"], sent: Posted, maker: Maker
) -> Response:
    data = _open(maker, sent, sent.confirmed).data
    text = {
        "hourly": lambda: data.hourly_file,
        "half-day": lambda: data.half_day_file,
        "light": lambda: data.light_file,
    }[kind]()
    return _download(text, "text/csv", f"weather-light-{kind}-{data.wanted.start}.csv")


@router.get("/chart/{kind}")
def old_address(request: Request, kind: str) -> RedirectResponse:
    """The charts used to have a page each."""
    return RedirectResponse(f"/?{request.url.query}")
