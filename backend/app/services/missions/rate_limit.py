"""Limite de creacion de intentos de mision por usuario (docs/CONTRACT_PHASE6.md §10.3).

Ventana deslizante de 60 minutos en memoria del proceso, igual que el del tutor. Solo
cuentan las creaciones nuevas de intento; reiniciar o reanudar no consume cupo.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 3600.0
MAX_TRACKED_USERS = 10_000


class MissionStartRateLimiter:
    """Cuenta creaciones de intento por usuario en una ventana deslizante."""

    def __init__(
        self,
        window_seconds: float = WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, hits: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while hits and hits[0] <= cutoff:
            hits.popleft()

    def allow(self, key: str, limit: int) -> bool:
        """Registra una creacion si cabe en la ventana. False si se alcanza ``limit``."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= MAX_TRACKED_USERS:
                    self._purge_idle(now)
                hits = deque()
                self._hits[key] = hits
            self._prune(hits, now)
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def _purge_idle(self, now: float) -> None:
        for key in list(self._hits):
            hits = self._hits[key]
            self._prune(hits, now)
            if not hits:
                del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_LIMITER = MissionStartRateLimiter()


def get_start_rate_limiter() -> MissionStartRateLimiter:
    """Limitador compartido del proceso (los tests lo reinician con ``reset``)."""
    return _LIMITER
