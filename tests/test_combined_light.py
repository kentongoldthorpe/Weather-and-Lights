import datetime as dt
import logging

import pytest

from weather_light.core.combined import CombinedLightSource
from weather_light.core.models import LIGHT_FIELDS, LightDay
from weather_light.core.ports import LightSourceError

DAY = dt.date(2026, 12, 20)
NOON = dt.datetime(2026, 12, 20, 12, tzinfo=dt.UTC)
SUPPLIED_BY_API = [f for f in LIGHT_FIELDS if f not in ("bmnt", "eent")]


class FakeSource:
    def __init__(self, name, fields=LIGHT_FIELDS, **values):
        self.name, self.fields, self.values = name, fields, values

    def get_light(self, lat, lon, time_zone, start, days):
        times = {
            field: NOON if field in self.fields else None
            for field in LIGHT_FIELDS
            if field != "moon_illum_pct"
        }
        row = {
            "date": start,
            "lat": lat,
            "lon": lon,
            "moon_illum_pct": 50,
            "sources": dict.fromkeys(self.fields, self.name),
            **times,
            **self.values,
        }
        return [LightDay.model_validate(row)] * days


class BrokenSource:
    def get_light(self, lat, lon, time_zone, start, days):
        raise LightSourceError("down")


def combine(*sources):
    return CombinedLightSource(sources).get_light(0, 0, "UTC", DAY, 1)[0]


def test_later_source_fills_only_fields_the_first_does_not_supply():
    row = combine(FakeSource("api", SUPPLIED_BY_API), FakeSource("calculated"))
    assert row.bmnt == NOON and row.eent == NOON
    assert row.sources == {
        **dict.fromkeys(SUPPLIED_BY_API, "api"),
        "bmnt": "calculated",
        "eent": "calculated",
    }


def test_event_the_first_source_says_does_not_happen_is_kept():
    row = combine(FakeSource("api", sunrise=None), FakeSource("calculated"))
    assert row.sunrise is None
    assert row.sources["sunrise"] == "api"


def test_failed_source_is_skipped():
    row = combine(BrokenSource(), FakeSource("calculated"))
    assert set(row.sources.values()) == {"calculated"}


def test_error_when_every_source_fails():
    with pytest.raises(LightSourceError):
        combine(BrokenSource(), BrokenSource())


def test_disagreement_is_logged(caplog):
    late = NOON + dt.timedelta(minutes=5)
    with caplog.at_level(logging.WARNING):
        row = combine(FakeSource("api"), FakeSource("calculated", sunset=late))
    assert row.sunset == NOON
    assert "sunset" in caplog.text
