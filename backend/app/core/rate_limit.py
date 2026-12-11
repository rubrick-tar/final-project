import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.hits: defaultdict[tuple[str, str], deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        self.check((client, request.url.path))

    def check(self, key: tuple[str, str]) -> None:
        hits = self.hits[key]
        now = time.monotonic()
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if len(hits) >= self.limit:
            retry_after = int(self.window_seconds - (now - hits[0])) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests",
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)

    def reset(self) -> None:
        self.hits.clear()


auth_rate_limiter = RateLimiter(limit=10, window_seconds=60)
expensive_rate_limiter = RateLimiter(limit=30, window_seconds=60)
