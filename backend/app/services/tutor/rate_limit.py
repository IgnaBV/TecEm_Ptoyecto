"""Limite de peticiones al tutor por sesion (docs/CONTRACT_PHASE5.md §9).

Ventana deslizante de 60 s por ``session_id`` en memoria del proceso. Limitacion
conocida: solo vale para un proceso (igual que el candado de sesion de la Fase 4).
Cuentan ``message`` y ``explain-error``; ``suggestions`` no.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60.0
# Cota de sesiones distintas recordadas (se purgan las inactivas al superarla).
MAX_TRACKED_SESSIONS = 10_000


class TutorRateLimiter:
    """Cuenta peticiones por sesion en una ventana deslizante."""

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

    def allow(self, session_id: str, limit: int) -> bool:
        """Registra la peticion si cabe en la ventana. False si se supera ``limit``."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(session_id)
            if hits is None:
                if len(self._hits) >= MAX_TRACKED_SESSIONS:
                    self._purge_idle(now)
                hits = deque()
                self._hits[session_id] = hits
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


_LIMITER = TutorRateLimiter()


def get_rate_limiter() -> TutorRateLimiter:
    """Dependencia FastAPI (sobrescribible en tests)."""
    return _LIMITER
