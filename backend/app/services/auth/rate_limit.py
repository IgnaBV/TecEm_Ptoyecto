"""Limites de peticiones de autenticacion en memoria (docs/CONTRACT_PHASE5_1.md §5.5).

Ventana deslizante, igual que el limite del tutor. Solo vale para un proceso.
- login: por IP y por correo normalizado (ambos cuentan siempre).
- register: por IP.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

from app.core.config import Settings

MINUTE_SECONDS = 60.0
HOUR_SECONDS = 3600.0
# Cota de claves recordadas (se purgan las inactivas al superarla).
MAX_TRACKED_KEYS = 10_000


class SlidingWindowRateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        """Registra la peticion si cabe en la ventana. False si se supera ``limit``."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= MAX_TRACKED_KEYS:
                    self._purge_idle(now)
                hits = deque()
                self._hits[key] = hits
            cutoff = now - window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def _purge_idle(self, now: float) -> None:
        cutoff = now - HOUR_SECONDS
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_LIMITER = SlidingWindowRateLimiter()


def allow_login(client_ip: str, email: str, settings: Settings) -> bool:
    limit = settings.AUTH_LOGIN_RATE_LIMIT_PER_MINUTE
    by_ip = _LIMITER.allow(f"login:ip:{client_ip}", limit, MINUTE_SECONDS)
    by_email = _LIMITER.allow(f"login:email:{email}", limit, MINUTE_SECONDS)
    return by_ip and by_email


def allow_register(client_ip: str, settings: Settings) -> bool:
    limit = settings.AUTH_REGISTER_RATE_LIMIT_PER_HOUR
    return _LIMITER.allow(f"register:ip:{client_ip}", limit, HOUR_SECONDS)


def reset_rate_limits() -> None:
    _LIMITER.reset()
