import datetime as dt
import logging
from collections.abc import Sequence

from weather_light.core.compare import disagreements
from weather_light.core.models import LIGHT_FIELDS, LightDay
from weather_light.core.ports import LightSource, LightSourceError

log = logging.getLogger(__name__)


class CombinedLightSource:
    """Takes each field from the first source, in order, that supplies it."""

    def __init__(self, sources: Sequence[LightSource]):
        self.sources = sources

    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        answers = []
        for source in self.sources:
            try:
                answers.append(source.get_light(lat, lon, time_zone, start, days))
            except LightSourceError as error:
                log.warning("Skipping %s: %s", type(source).__name__, error)
        if not answers:
            raise LightSourceError("No light source answered")
        return [_combine(rows) for rows in zip(*answers, strict=True)]


def _combine(rows: tuple[LightDay, ...]) -> LightDay:
    """Merge one date's rows, and log where later rows disagree with the first."""
    first = rows[0]
    values = {}
    sources = dict(first.sources)
    for row in rows[1:]:
        for difference in disagreements(row, first):
            log.warning(
                "Light sources disagree at %s,%s on %s: %s",
                row.lat,
                row.lon,
                row.date,
                difference,
            )
        for field in LIGHT_FIELDS:
            if field not in sources and field in row.sources:
                values[field] = getattr(row, field)
                sources[field] = row.sources[field]
    return first.model_copy(update={**values, "sources": sources})
