import threading
import time
from collections.abc import Callable, Hashable


class ExpiringCache[Key: Hashable, Value]:
    """Keeps values for a limited time, and drops the oldest when full."""

    def __init__(
        self,
        seconds: float,
        size: int = 256,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.seconds = seconds
        self.size = size
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[Key, tuple[float, Value]] = {}

    def get(self, key: Key) -> Value | None:
        with self._lock:
            expires, value = self._items.get(key, (0.0, None))
            return value if self._clock() < expires else None

    def set(self, key: Key, value: Value) -> None:
        with self._lock:
            self._items.pop(key, None)  # so that it goes to the end, as the newest
            self._items[key] = (self._clock() + self.seconds, value)
            if len(self._items) > self.size:
                del self._items[next(iter(self._items))]
