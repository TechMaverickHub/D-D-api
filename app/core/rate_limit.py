"""In-memory sliding-window limiter. One Uvicorn worker is assumed (see architecture.md)."""

import time
from collections import defaultdict, deque

from app.core.exceptions import RateLimited


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, bucket: str, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        hits = self._hits[(bucket, key)]
        while hits and now - hits[0] >= window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise RateLimited(max(1, int(window_seconds - (now - hits[0]))))
        hits.append(now)
