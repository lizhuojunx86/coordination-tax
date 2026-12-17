from __future__ import annotations

import threading
from dataclasses import dataclass

from .model import Usage


class BudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens. Fill from the provider's own pricing page on the day you run."""

    input: float
    output: float
    cached_input: float

    def cost(self, u: Usage) -> float:
        uncached = max(u.tokens_in - u.tokens_cached, 0)
        return (
            uncached * self.input + u.tokens_cached * self.cached_input + u.tokens_out * self.output
        ) / 1_000_000


class BudgetGuard:
    """Fail-closed spend cap shared across threads.

    reserve() is called before each model call with a worst-case estimate; if the
    reservation would cross the cap, the call never happens. settle() replaces the
    reservation with the real cost.
    """

    def __init__(self, cap_usd: float):
        if cap_usd <= 0:
            raise ValueError("cap must be positive")
        self.cap = cap_usd
        self.spent = 0.0
        self.reserved = 0.0
        self._lock = threading.Lock()

    def reserve(self, est_usd: float) -> None:
        with self._lock:
            if self.spent + self.reserved + est_usd > self.cap:
                raise BudgetExceeded(
                    f"cap ${self.cap:.2f}: spent ${self.spent:.2f}, "
                    f"reserved ${self.reserved:.2f}, next ${est_usd:.2f}"
                )
            self.reserved += est_usd

    def settle(self, est_usd: float, actual_usd: float) -> None:
        with self._lock:
            self.reserved -= est_usd
            self.spent += actual_usd

    @property
    def remaining(self) -> float:
        with self._lock:
            return self.cap - self.spent - self.reserved
