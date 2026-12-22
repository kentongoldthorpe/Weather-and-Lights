import os
import tomllib
from pathlib import Path

from weather_light.core.effects import Thresholds

DEFAULT = Path(__file__).parent.parent / "thresholds.toml"
VARIABLE = "WEATHER_LIGHT_THRESHOLDS"


def load_thresholds(path: Path | None = None) -> Thresholds:
    """Thresholds from a file, by default the one named in the environment."""
    path = path or Path(os.environ.get(VARIABLE, DEFAULT))
    return Thresholds.model_validate(tomllib.loads(path.read_text()))
