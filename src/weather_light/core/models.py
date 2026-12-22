import datetime as dt

from pydantic import AwareDatetime, BaseModel, Field

LIGHT_FIELDS = (
    "bmnt",
    "bmct",
    "sunrise",
    "sunset",
    "eect",
    "eent",
    "moonrise",
    "moonset",
    "moon_illum_pct",
)


class LightDay(BaseModel):
    """Light data for one local date, with times in UTC.

    A time is None when the event does not happen on that date, such as sunrise in
    a polar winter. `sources` names where each field came from, and a field missing
    from it was not supplied by any source.
    """

    date: dt.date
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    bmnt: AwareDatetime | None  # begin morning nautical twilight, sun at -12 degrees
    bmct: AwareDatetime | None  # begin morning civil twilight, sun at -6 degrees
    sunrise: AwareDatetime | None
    sunset: AwareDatetime | None
    eect: AwareDatetime | None  # end evening civil twilight
    eent: AwareDatetime | None  # end evening nautical twilight
    moonrise: AwareDatetime | None
    moonset: AwareDatetime | None
    moon_illum_pct: int = Field(ge=0, le=100)  # at local noon
    sources: dict[str, str]
