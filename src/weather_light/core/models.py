import datetime as dt

from pydantic import AwareDatetime, BaseModel, Field


class LightDay(BaseModel):
    date: dt.date
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    source: str
    bmnt: AwareDatetime
    sunrise: AwareDatetime
    sunset: AwareDatetime
    eent: AwareDatetime
    moonrise: AwareDatetime | None
    moonset: AwareDatetime | None
    moon_illum_pct: int = Field(ge=0, le=100)
