import threading
import time
from collections.abc import Callable


class CircuitBreaker:
    """Stops calls to a service for a while after it fails several times in a row.

    Once the break is over, one caller may try again. The rest stay blocked until
    that call succeeds, or until another break has passed.
    """

    def __init__(
        self,
        max_failures: int = 3,
        break_seconds: float = 300,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_failures = max_failures
        self.break_seconds = break_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._retry_at = 0.0

    def allow(self) -> bool:
        """Whether to make a call now. If so, report how it went."""
        with self._lock:
            if self._failures < self.max_failures:
                return True
            now = self._clock()
            if now < self._retry_at:
                return False
            self._retry_at = now + self.break_seconds  # blocks everyone else
            return True

    def succeeded(self) -> None:
        with self._lock:
            self._failures = 0

    def failed(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.max_failures:
                self._retry_at = self._clock() + self.break_seconds
