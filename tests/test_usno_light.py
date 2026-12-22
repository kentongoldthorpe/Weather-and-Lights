import datetime as dt
import json
from pathlib import Path

import httpx
import pytest

from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.usno_light import UsnoLightSource
from weather_light.core.compare import disagreements
from weather_light.core.models import LIGHT_FIELDS
from weather_light.core.ports import LightSourceError

ROOT = Path(__file__).parent
BOISE = (43.6135, -116.2035, "America/Boise")
UTQIAGVIK = (71.29, -156.79, "America/Anchorage")
FAIRBANKS = (64.84, -147.72, "America/Anchorage")
KABUL = (34.5, 69.2, "Asia/Kabul")
SAVED = [
    (ROOT.parent / "examples/usno_oneday.json", BOISE, dt.date(2026, 12, 20)),
    (ROOT / "usno/utqiagvik_june.json", UTQIAGVIK, dt.date(2026, 6, 21)),
    (ROOT / "usno/utqiagvik_december.json", UTQIAGVIK, dt.date(2026, 12, 21)),
    (ROOT / "usno/fairbanks_june.json", FAIRBANKS, dt.date(2026, 6, 21)),
    (ROOT / "usno/kabul_december.json", KABUL, dt.date(2026, 12, 20)),
]


def source_from(handler) -> UsnoLightSource:
    return UsnoLightSource(httpx.Client(transport=httpx.MockTransport(handler)))


def saved_row(path, place, day):
    source = source_from(lambda request: httpx.Response(200, text=path.read_text()))
    return source.get_light(*place, day, 1)[0]


def test_reads_boise_response():
    row = saved_row(*SAVED[0])
    assert row.bmct == dt.datetime(2026, 12, 20, 14, 42, tzinfo=dt.UTC)
    assert row.sunrise == dt.datetime(2026, 12, 20, 15, 14, tzinfo=dt.UTC)
    assert row.sunset == dt.datetime(2026, 12, 21, 0, 11, tzinfo=dt.UTC)
    assert row.eect == dt.datetime(2026, 12, 21, 0, 43, tzinfo=dt.UTC)
    assert row.moonrise == dt.datetime(2026, 12, 20, 21, 4, tzinfo=dt.UTC)
    assert row.moonset == dt.datetime(2026, 12, 20, 11, 23, tzinfo=dt.UTC)
    assert row.moon_illum_pct == 85
    assert set(LIGHT_FIELDS) - row.sources.keys() == {"bmnt", "eent"}
    assert set(row.sources.values()) == {"usno"}


def test_midnight_sun_has_no_sunrise_or_sunset():
    row = saved_row(*SAVED[1])
    assert row.sunrise is None and row.sunset is None
    assert row.sources["sunrise"] == "usno"


@pytest.mark.parametrize(
    ("path", "place", "day"), SAVED, ids=[saved[0].stem for saved in SAVED]
)
def test_calculated_light_agrees_with_naval_observatory(path, place, day):
    calculated = AstralLightSource().get_light(*place, day, 1)[0]
    assert disagreements(calculated, saved_row(path, place, day)) == []


def test_asks_for_each_date_with_its_utc_offset():
    asked = []

    def handler(request):
        asked.append(dict(request.url.params))
        return httpx.Response(200, text=SAVED[0][0].read_text())

    source_from(handler).get_light(*BOISE, dt.date(2026, 12, 20), 2)
    assert sorted(asked, key=lambda params: params["date"]) == [
        {"date": "2026-12-20", "coords": "43.6135,-116.2035", "tz": "-7"},
        {"date": "2026-12-21", "coords": "43.6135,-116.2035", "tz": "-7"},
    ]


def test_covers_the_whole_day_when_clocks_change():
    # Boise's 1 November 2026 runs from 00:00 UTC-6 to 24:00 UTC-7, so a moonrise
    # at 00:30 UTC-6 is only in the UTC-6 answer: in UTC-7 it is the day before.
    def handler(request):
        summer = request.url.params["tz"] == "-6"
        moon = [{"phen": "Rise", "time": "00:30"}] if summer else []
        data = {"fracillum": "50%", "sundata": [], "moondata": moon}
        return httpx.Response(200, text=json.dumps({"properties": {"data": data}}))

    row = source_from(handler).get_light(*BOISE, dt.date(2026, 11, 1), 1)[0]
    assert row.moonrise == dt.datetime(2026, 11, 1, 6, 30, tzinfo=dt.UTC)


def test_answers_are_reused():
    asked = []

    def handler(request):
        asked.append(request)
        return httpx.Response(200, text=SAVED[0][0].read_text())

    source = source_from(handler)
    first = source.get_light(*BOISE, dt.date(2026, 12, 20), 1)
    assert source.get_light(*BOISE, dt.date(2026, 12, 20), 1) == first
    assert len(asked) == 1


def time_out(request):
    raise httpx.ConnectTimeout("too slow")


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(400, json={"error": "no"}),
        lambda request: httpx.Response(200, text="<html>Down for maintenance"),
        lambda request: httpx.Response(200, json={"properties": {}}),
        time_out,
    ],
    ids=["refused", "not json", "wrong shape", "timeout"],
)
def test_failures_are_light_source_errors(handler):
    source = source_from(handler)
    with pytest.raises(LightSourceError):
        source.get_light(*BOISE, dt.date(2026, 12, 20), 1)


def test_disagreements_reports_time_illumination_and_missing_events():
    row = saved_row(*SAVED[0])
    assert row.sunset is not None
    changed = row.model_copy(
        update={
            "sunrise": None,
            "sunset": row.sunset + dt.timedelta(minutes=5),
            "moon_illum_pct": 80,
        }
    )
    found = disagreements(changed, row)
    assert [text.split(":")[0] for text in found] == [
        "sunrise",
        "sunset",
        "moon_illum_pct",
    ]


class Service:
    """A stand-in for the service whose status can be changed."""

    def __init__(self):
        self.status = 200
        self.requests = 0

    def __call__(self, request):
        self.requests += 1
        return httpx.Response(self.status, text=SAVED[0][0].read_text())


def ask_and_fail(source, start, days=1):
    with pytest.raises(LightSourceError):
        source.get_light(*BOISE, start, days)


def test_service_is_left_alone_after_three_failed_queries():
    service = Service()
    source = source_from(service)
    known, new = dt.date(2026, 12, 20), dt.date(2027, 1, 1)
    source.get_light(*BOISE, known, 1)

    service.status = 503
    ask_and_fail(source, new, days=14)  # many requests, but one failure
    ask_and_fail(source, new)
    service.status = 200
    source.get_light(*BOISE, new, 1)  # still allowed, and resets the count

    service.status = 503
    for _ in range(3):
        ask_and_fail(source, new + dt.timedelta(days=30))
    service.status = 200
    asked = service.requests
    ask_and_fail(source, new + dt.timedelta(days=30))
    assert service.requests == asked
    assert source.get_light(*BOISE, known, 1)  # saved answers still work


def test_refused_queries_do_not_pause_the_service():
    service = Service()
    source = source_from(service)
    service.status = 400
    for _ in range(5):
        ask_and_fail(source, dt.date(2150, 1, 1))
    service.status = 200
    assert source.get_light(*BOISE, dt.date(2026, 12, 20), 1)


def test_malformed_answers_are_not_kept():
    bodies = [{"properties": {"data": {}}}, json.loads(SAVED[0][0].read_text())]
    source = source_from(lambda request: httpx.Response(200, json=bodies.pop(0)))
    ask_and_fail(source, dt.date(2026, 12, 20))
    assert source.get_light(*BOISE, dt.date(2026, 12, 20), 1)
