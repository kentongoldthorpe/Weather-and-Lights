import datetime as dt
import threading
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from weather_light.adapters.circuit_breaker import CircuitBreaker
from weather_light.core.models import LightDay
from weather_light.core.ports import LightSourceError

URL = "https://aa.usno.navy.mil/api/rstt/oneday"
TIMEOUT = 5  # seconds
WORKERS = 4  # requests at once, to go easy on a public service
CACHE_SIZE = 1024  # answers kept
PHENOMENA = {
    "bmct": ("sundata", "Begin Civil Twilight"),
    "sunrise": ("sundata", "Rise"),
    "sunset": ("sundata", "Set"),
    "eect": ("sundata", "End Civil Twilight"),
    "moonrise": ("moondata", "Rise"),
    "moonset": ("moondata", "Set"),
}


@dataclass(frozen=True)
class Question:
    lat: float
    lon: float
    day: dt.date
    offset: dt.timedelta  # from UTC


@dataclass(frozen=True)
class Answer:
    events: dict[str, list[dt.datetime]]  # by LightDay field, in UTC
    illum_pct: int


class UsnoLightSource:
    """Light data from the US Naval Observatory, which has no nautical twilight."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        breaker: CircuitBreaker | None = None,
    ):
        self.client = client or httpx.Client(timeout=TIMEOUT)
        self.breaker = breaker or CircuitBreaker()
        # Answers never change for a given place and date.
        self._cache: dict[Question, Answer] = {}
        self._cache_lock = threading.Lock()

    def get_light(
        self, lat: float, lon: float, time_zone: str, start: dt.date, days: int
    ) -> list[LightDay]:
        zone = ZoneInfo(time_zone)
        questions = {
            day: [Question(lat, lon, day, offset) for offset in _utc_offsets(day, zone)]
            for day in (start + dt.timedelta(days=n) for n in range(days))
        }
        answers = self._get_answers(q for asked in questions.values() for q in asked)
        return [
            _light_day(day, zone, asked[0], [answers[q] for q in asked])
            for day, asked in questions.items()
        ]

    def _get_answers(self, questions: Iterable[Question]) -> dict[Question, Answer]:
        """Answers from the cache, and from the service for the rest."""
        wanted = list(questions)
        with self._cache_lock:
            answers = {q: self._cache[q] for q in wanted if q in self._cache}
        missing = [q for q in wanted if q not in answers]
        if not missing:
            return answers
        # One query counts once with the breaker, however many requests it makes.
        if not self.breaker.allow():
            raise LightSourceError(
                "Naval Observatory is paused after repeated failures"
            )
        pool = ThreadPoolExecutor(WORKERS)
        try:
            answers.update(zip(missing, pool.map(self._ask, missing), strict=True))
        except httpx.HTTPError as error:
            if _is_bad_request(error):
                self.breaker.succeeded()  # the service is up, but refused this query
            else:
                self.breaker.failed()
            raise LightSourceError(
                f"Naval Observatory request failed: {error}"
            ) from error
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            self.breaker.failed()
            raise LightSourceError(
                f"Naval Observatory answer not understood: {error!r}"
            ) from error
        finally:
            # After a failure, don't wait for the other days.
            pool.shutdown(wait=False, cancel_futures=True)
        self.breaker.succeeded()
        return answers

    def _ask(self, question: Question) -> Answer:
        params = {
            "date": question.day.isoformat(),
            "coords": f"{question.lat},{question.lon}",
            "tz": f"{question.offset / dt.timedelta(hours=1):g}",
        }
        response = self.client.get(URL, params=params)
        response.raise_for_status()
        answer = _parse(question, response.json()["properties"]["data"])
        with self._cache_lock:
            self._cache[question] = answer
            if len(self._cache) > CACHE_SIZE:
                del self._cache[next(iter(self._cache))]  # the oldest
        return answer


def _is_bad_request(error: httpx.HTTPError) -> bool:
    return (
        isinstance(error, httpx.HTTPStatusError)
        and error.response.status_code == httpx.codes.BAD_REQUEST
    )


def _utc_offsets(day: dt.date, zone: ZoneInfo) -> list[dt.timedelta]:
    """The UTC offsets in use on a local date, with the one at noon first.

    The service uses one offset for the whole day, so when the clocks change it
    takes both to cover every hour of the local date.
    """
    offsets = []
    for time in (dt.time(12), dt.time.min, dt.time.max):
        offset = dt.datetime.combine(day, time, zone).utcoffset()
        if offset is not None and offset not in offsets:
            offsets.append(offset)
    return offsets


def _parse(question: Question, data: dict[str, Any]) -> Answer:
    def times(group: str, phen: str) -> list[dt.datetime]:
        return [
            dt.datetime.combine(
                question.day,
                dt.time.fromisoformat(event["time"]),
                dt.timezone(question.offset),
            ).astimezone(dt.UTC)
            for event in data[group]
            if event["phen"] == phen
        ]

    return Answer(
        events={field: times(*names) for field, names in PHENOMENA.items()},
        illum_pct=int(data["fracillum"].rstrip("%")),
    )


def _light_day(
    day: dt.date, zone: ZoneInfo, noon: Question, answers: list[Answer]
) -> LightDay:
    """One row from the answers for a date, of which the first is the noon one."""

    def first(field: str) -> dt.datetime | None:
        times = [when for answer in answers for when in answer.events[field]]
        on_day = [when for when in times if when.astimezone(zone).date() == day]
        return min(on_day, default=None)

    return LightDay(
        date=day,
        lat=noon.lat,
        lon=noon.lon,
        bmnt=None,
        bmct=first("bmct"),
        sunrise=first("sunrise"),
        sunset=first("sunset"),
        eect=first("eect"),
        eent=None,
        moonrise=first("moonrise"),
        moonset=first("moonset"),
        moon_illum_pct=answers[0].illum_pct,
        sources=dict.fromkeys([*PHENOMENA, "moon_illum_pct"], "usno"),
    )
