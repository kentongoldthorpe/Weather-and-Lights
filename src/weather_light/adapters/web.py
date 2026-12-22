"""The page where people ask for charts, and the PowerPoint version of them."""

import datetime as dt
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError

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
from weather_light.core.effects import Thresholds
from weather_light.core.ports import LightSource, WeatherSource, WeatherSourceError
from weather_light.core.timeline import MARGIN, nights

FOLDER = Path(__file__).parent.parent / "web"
MAX_DAYS = 7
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
    """An address that changes with the file, so browsers do not keep an old one."""
    changed = (FOLDER / "static" / name).stat().st_mtime_ns
    return f"/static/{name}?v={changed}"


class ChartRequest(BaseModel):
    lat: Latitude
    lon: Longitude
    time_zone: TimeZone
    start: dt.date
    days: Annotated[int, Field(ge=1, le=MAX_DAYS)] = 5


@dataclass(frozen=True)
class Charts:
    light: LightChart
    weather: WeatherChart | None
    problem: str = ""  # why there is no weather


@dataclass(frozen=True)
class ChartMaker:
    light: Annotated[LightSource, Depends(light_source)]
    weather: Annotated[WeatherSource, Depends(weather_source)]
    limits: Annotated[Thresholds, Depends(thresholds)]

    def make(self, wanted: ChartRequest) -> Charts:
        where = (wanted.lat, wanted.lon, wanted.time_zone)
        place = Place(*where)
        # A night ends on the next date, and the chart needs the days around it.
        first = wanted.start - dt.timedelta(days=MARGIN)
        rows = self.light.get_light(*where, first, wanted.days + 1 + 2 * MARGIN)
        light = chart_data.light_chart(place, nights(rows, place.zone), rows)
        try:
            days = self.weather.get_weather(*where, wanted.start, wanted.days)
            hours = [self.weather.get_hours(*where, day.date) for day in days]
            # An evening's crossover can be after midnight.
            after = self.weather.get_hours(*where, rows[MARGIN + wanted.days].date)
        except WeatherSourceError as error:
            return Charts(light, None, str(error))
        dates = rows[MARGIN : MARGIN + wanted.days]
        crossover = estimate_crossover(
            place, [day.date for day in days], [*hours, after]
        )
        weather = chart_data.weather_chart(
            place, days, hours, dates, self.limits, crossover
        )
        return Charts(light, weather)


Maker = Annotated[ChartMaker, Depends()]


@cache
def _time_zones() -> list[str]:
    """Names such as America/Boise, without the older aliases."""
    skipped = ("Etc/", "SystemV/", "US/", "posix/", "right/")
    names = available_timezones()
    return ["UTC", *sorted(n for n in names if "/" in n and not n.startswith(skipped))]


def _page(
    request: Request, charts: Charts | None = None, errors: list[str] | None = None
) -> HTMLResponse:
    values = {
        "start": dt.date.today().isoformat(),
        "days": "5",
        **request.query_params,
    }
    context = {
        "values": values,
        "charts": charts,
        "errors": errors or [],
        "time_zones": _time_zones(),
        "max_days": MAX_DAYS,
        "drawing": chart_data,
        "method": method,
        "static": _static,
        "level_key": chart_data.LEVEL_KEY,
        "level_letters": chart_data.LETTERS,
        "light_key": chart_data.LIGHT_KEY,
    }
    status = 422 if errors else 200
    return templates.TemplateResponse(request, "index.html", context, status)


def _errors(error: ValidationError) -> list[str]:
    found = []
    for item in error.errors():
        name = str(item["loc"][0])
        message = item["msg"].removeprefix("Value error, ")
        found.append(f"{LABELS.get(name, name)}: {message}")
    return found


@router.get("/")
def home(request: Request, maker: Maker) -> HTMLResponse:
    if not request.query_params:
        return _page(request)
    try:
        wanted = ChartRequest.model_validate(dict(request.query_params))
    except ValidationError as error:
        return _page(request, errors=_errors(error))
    return _page(request, maker.make(wanted))


@router.get("/slides")
def slides(request: Request, maker: Maker) -> Response:
    try:
        wanted = ChartRequest.model_validate(dict(request.query_params))
    except ValidationError as error:
        return _page(request, errors=_errors(error))
    charts = maker.make(wanted)
    name = f"weather-light-{wanted.start}.pptx"
    return Response(
        make_slides(charts.light, charts.weather),
        media_type=PPTX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/chart/{kind}")
def old_address(request: Request, kind: str) -> RedirectResponse:
    """The charts used to have a page each."""
    return RedirectResponse(f"/?{request.url.query}")
