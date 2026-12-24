import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from weather_light.adapters.api import app, light_source, weather_source
from weather_light.adapters.astral_light import AstralLightSource
from weather_light.adapters.nws_weather import NwsWeatherSource

SAVED = Path(__file__).parent / "nws"


@pytest.fixture
def client(monkeypatch):
    def handler(request):
        kind = "point" if request.url.path.startswith("/points/") else "grid"
        body = json.loads((SAVED / f"boise_{kind}.json").read_text())
        return httpx.Response(200, json=body)

    source = NwsWeatherSource(httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setitem(app.dependency_overrides, light_source, AstralLightSource)
    monkeypatch.setitem(app.dependency_overrides, weather_source, lambda: source)
    return TestClient(app)
