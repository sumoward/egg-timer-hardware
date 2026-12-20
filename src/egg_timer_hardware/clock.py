"""Monotonic clock abstractions so countdowns never drift across pauses or jitter."""

from __future__ import annotations

import time
from typing import Protocol


class Clock(Protocol):
    """Source of monotonically non-decreasing seconds."""

    def now(self) -> float:
        """Return current monotonic time in seconds."""
        ...


class MonotonicClock:
    """Production clock backed by time.monotonic()."""

    def now(self) -> float:
        return time.monotonic()


class ScaledMonotonicClock:
    """Monotonic clock that advances at a fixed multiplier (for fast simulator demos)."""

    def __init__(self, scale: float = 1.0) -> None:
        if scale <= 0:
            raise ValueError(f"Clock scale must be positive, got {scale}.")
        self._scale = scale
        self._anchor_real = time.monotonic()
        self._anchor_virtual = 0.0

    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, new_scale: float) -> None:
        if new_scale <= 0:
            raise ValueError(f"Clock scale must be positive, got {new_scale}.")
        now_real = time.monotonic()
        self._anchor_virtual += (now_real - self._anchor_real) * self._scale
        self._anchor_real = now_real
        self._scale = new_scale

    def now(self) -> float:
        return self._anchor_virtual + (time.monotonic() - self._anchor_real) * self._scale


class FakeClock:
    """Deterministic controllable clock for unit tests."""

    def __init__(self, initial: float = 0.0) -> None:
        self._now = float(initial)

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        if seconds < 0:
            raise ValueError("FakeClock cannot move backwards.")
        self._now += float(seconds)
        return self._now

    def set(self, value: float) -> float:
        if value < self._now:
            raise ValueError("FakeClock cannot move backwards.")
        self._now = float(value)
        return self._now
