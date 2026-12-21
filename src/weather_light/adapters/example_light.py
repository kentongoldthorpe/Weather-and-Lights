import datetime as dt
import json
from pathlib import Path

from weather_light.core.models import LightDay


class ExampleLightSource:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def get_light(
        self, lat: float, lon: float, start: dt.date, days: int
    ) -> list[LightDay]:
        rows = json.loads(self.path.read_text())
        return [LightDay.model_validate(row) for row in rows]


if __name__ == "__main__":
    example = ExampleLightSource(
        "light.json"
    )
    for day in example.get_light(43.6, -116.2, dt.date(2026, 12, 20), 2):
        print(day.date, day.sunrise)
