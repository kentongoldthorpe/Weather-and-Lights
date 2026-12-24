import datetime as dt
import re
import threading

import httpx
import pytest

from weather_light.adapters import ready
from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.nws_weather import NwsWeatherSource
from weather_light.core.ports import WeatherSourceError

BOISE = (43.6135, -116.2035, "America/Boise")


def test_pages_are_compressed(client):
    response = client.get("/", headers={"Accept-Encoding": "gzip"})
    assert response.headers["content-encoding"] == "gzip"


def test_browsers_keep_only_the_current_version_of_a_file(client):
    page = client.get("/").text
    for address in re.findall(r'"(/static/[^"]+)"', page):
        kept = client.get(address).headers["cache-control"]
        assert "immutable" in kept
        plain = address.split("?")[0]
        for other in (plain, f"{plain}?v=old"):
            assert client.get(other).headers["cache-control"] == "no-cache"


def test_places_are_read_from_text():
    text = "43.6135, -116.2035, America/Boise; 25.79,-80.29,America/New_York;"
    assert ready.places(text) == [BOISE, (25.79, -80.29, "America/New_York")]
    assert ready.places("") == []


@pytest.mark.parametrize("text", ["43.6", "95,0,UTC", "1,2,Mars/Base", "1,2,UTC,3"])
def test_wrong_places_are_explained(text):
    with pytest.raises(ValueError, match="WEATHER_LIGHT_PLACES"):
        ready.places(text)


class Weather(NwsWeatherSource):
    def __init__(self, error=None):
        super().__init__(
            httpx.Client(
                transport=httpx.MockTransport(lambda request: httpx.Response(503))
            )
        )
        self.error, self.asked, self.twice = error, [], threading.Event()

    def refresh(self, lat, lon):
        self.asked.append((lat, lon))
        if len(self.asked) >= 2:
            self.twice.set()
        if self.error:
            raise self.error


@pytest.mark.parametrize(
    "error", [None, WeatherSourceError("down"), RuntimeError("surprise")]
)
def test_places_are_kept_ready_even_after_a_failure(error):
    weather = Weather(error)
    with ready.keep_ready([BOISE], AstralLightSource(), weather, every=0.01):
        assert weather.twice.wait(10)
    assert weather.asked[0] == BOISE[:2]


def test_nothing_is_asked_for_without_places():
    weather = Weather()
    before = threading.active_count()
    with ready.keep_ready([], AstralLightSource(), weather):
        assert threading.active_count() == before
    assert weather.asked == []


def test_refresh_keeps_the_old_forecast_when_the_service_fails(client):
    from weather_light.adapters.api import app, weather_source

    source = app.dependency_overrides[weather_source]()
    day = dt.date(2026, 12, 22)
    first = source.get_weather(*BOISE, day, 1)
    down = httpx.MockTransport(lambda request: httpx.Response(503))
    source.client = httpx.Client(transport=down)
    with pytest.raises(WeatherSourceError):
        source.refresh(*BOISE[:2])
    assert source.get_weather(*BOISE, day, 1) == first
