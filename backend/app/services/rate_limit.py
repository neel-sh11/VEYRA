import time
from collections import OrderedDict, deque
from threading import Lock

from fastapi import HTTPException


class BoundedRateLimiter:
    def __init__(self, max_keys: int = 10_000) -> None:
        self._max_keys = max_keys
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, key: str, limit: int, window: int = 60) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                if len(self._hits) >= self._max_keys:
                    self._hits.popitem(last=False)
                q = deque()
                self._hits[key] = q
            else:
                self._hits.move_to_end(key)

            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please try again shortly.",
                    headers={"Retry-After": str(window)},
                )
            q.append(now)


limiter = BoundedRateLimiter()
