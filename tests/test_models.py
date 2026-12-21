import json
from pathlib import Path

from weather_light.core.models import LightDay

EXAMPLE = Path(__file__).parent.parent / "examples" / "light.json"


def test_example_rows_are_valid():
    rows = json.loads(EXAMPLE.read_text())
    days = [LightDay.model_validate(row) for row in rows]
    assert len(days) == 2
    assert days[0].moonrise is None
    assert days[1].moonrise is not None
