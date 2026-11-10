"""Limitador de intentos en memoria (ventana deslizante) contra fuerza bruta."""
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class RateLimitExceeded(Exception):
    pass


class RateLimiter:
    def __init__(self, max_calls: int, window_seconds: float):
        self.max_calls = max_calls
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.max_calls:
                raise RateLimitExceeded(key)
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_settings = get_settings()
auth_limiter = RateLimiter(
    _settings.LOGIN_RATE_LIMIT_CALLS, _settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
)


def limit_auth_attempts(request: Request) -> None:
    """Dependencia FastAPI: máx. N intentos de login/registro por IP y ventana."""
    if not get_settings().RATE_LIMIT_ENABLED:
        return
    client = request.client.host if request.client else "unknown"
    try:
        auth_limiter.check(f"{client}:{request.url.path}")
    except RateLimitExceeded:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos. Intenta nuevamente en un minuto.",
        )
