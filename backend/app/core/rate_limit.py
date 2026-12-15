from collections import defaultdict, deque
import time
from typing import Deque, Dict
from fastapi import HTTPException, Request, status

from app.core.config import get_settings

settings = get_settings()


class InMemoryRateLimiter:
    """Sliding-window per-client rate limiter suitable for single-instance API protection."""

    def __init__(self, max_requests_per_minute: int = 120):
        self.max_requests = max_requests_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.time()
        window_start = now - 60.0
        q = self._hits[key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait before sending more requests.",
            )
        q.append(now)


rate_limiter = InMemoryRateLimiter(settings.RATE_LIMIT_PER_MINUTE)


async def rate_limit_dependency(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(client_ip)
