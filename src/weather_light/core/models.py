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


class WeatherPeriod(BaseModel):
    """Forecast for half a local day, with times in UTC.

    Values are the worst of the period, except where noted. A field missing from
    `sources` has no forecast, and one in `partial` has a forecast for only some of the
    period. A `ceiling_m` of None that is in `sources` means there is no ceiling.
    """

    start: AwareDatetime
    end: AwareDatetime
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    weather: list[str] | None = None  # such as "chance light snow showers"
    sky_cover_pct: float | None = None  # highest
    ceiling_m: float | None = None  # lowest
    visibility_m: float | None = None  # lowest
    wind_kph: float | None = None  # strongest sustained
    wind_direction_deg: int | None = None  # where the strongest wind comes from
    gust_kph: float | None = None
    precip_chance_pct: float | None = None  # highest for any part of the period
    precip_mm: float | None = None  # total, with snow as water
    snow_mm: float | None = None  # total depth
    humidity_pct: float | None = None  # highest
    dew_point_c: float | None = None  # highest
    notes: str = ""
    sources: dict[str, str] = {}
    partial: list[str] = []


class WeatherDay(BaseModel):
    """Forecast for one local date.

    `sources` and `partial` here are for the high and low, as in WeatherPeriod.
    """

    date: dt.date
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    issued: AwareDatetime | None  # None for values typed in or from a file without it
    high_c: float | None
    low_c: float | None
    morning: WeatherPeriod  # 0000 to 1200 local
    evening: WeatherPeriod  # 1200 to 2400 local
    sources: dict[str, str]
    partial: list[str]


# The National Weather Service's words for how likely or widespread, and how strong.
COVERAGES = (
    "areas",
    "brief",
    "chance",
    "definite",
    "few",
    "frequent",
    "intermittent",
    "isolated",
    "likely",
    "numerous",
    "occasional",
    "patchy",
    "periods",
    "scattered",
    "slight_chance",
    "widespread",
)
INTENSITIES = ("very_light", "light", "moderate", "heavy")


class WeatherItem(BaseModel):
    """One kind of weather, in the National Weather Service's words."""

    kind: str  # such as "snow_showers"
    intensity: str | None = None  # such as "light"
    coverage: str | None = None  # how likely or widespread, such as "slight_chance"

    @property
    def text(self) -> str:
        words = (self.coverage, self.intensity, self.kind)
        return " ".join(word for word in words if word).replace("_", " ")

    @classmethod
    def from_text(cls, text: str) -> "WeatherItem":
        """The opposite of `text`."""
        rest = "_".join(text.lower().split())
        found: dict[str, str | None] = {}
        for name, words in (("coverage", COVERAGES), ("intensity", INTENSITIES)):
            word = next((word for word in words if rest.startswith(f"{word}_")), None)
            found[name] = word
            rest = rest.removeprefix(f"{word}_") if word else rest
        return cls(kind=rest, **found)


class WeatherHour(BaseModel):
    """Forecast for one hour. A field missing from `sources` has no forecast."""

    start: AwareDatetime
    temperature_c: float | None = None
    heat_index_c: float | None = None  # the temperature when it is too cool for one
    wind_chill_c: float | None = None  # the temperature when it is too warm for one
    sky_cover_pct: float | None = None
    ceiling_m: float | None = None  # None but in `sources` when there is no ceiling
    visibility_m: float | None = None
    wind_kph: float | None = None
    wind_direction_deg: float | None = None
    gust_kph: float | None = None
    precip_chance_pct: float | None = None
    precip_mm: float | None = None  # in this hour, with snow as water
    snow_mm: float | None = None
    humidity_pct: float | None = None
    weather: list[WeatherItem] | None = None
    sources: dict[str, str] = {}
