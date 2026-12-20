"""egg, exactly. — Raspberry Pi GPIO egg timer and zero-hardware simulator."""

from egg_timer_hardware.clock import Clock, FakeClock, MonotonicClock, ScaledMonotonicClock
from egg_timer_hardware.hal import (
    ButtonId,
    BuzzerPattern,
    DisplayFrame,
    HardwareBackend,
    HardwareOutput,
    LedId,
    LedMode,
    PinConfig,
)
from egg_timer_hardware.presets import (
    EGG_ASSUMPTION,
    HARD,
    ICE_BATH_SECONDS,
    MEDIUM,
    PRESETS,
    SOFT,
    Preset,
    get_preset,
)
from egg_timer_hardware.state_machine import EggTimerStateMachine, TimerState, format_duration

__all__ = [
    "ButtonId",
    "BuzzerPattern",
    "Clock",
    "DisplayFrame",
    "EGG_ASSUMPTION",
    "EggTimerStateMachine",
    "FakeClock",
    "HARD",
    "HardwareBackend",
    "HardwareOutput",
    "ICE_BATH_SECONDS",
    "LedId",
    "LedMode",
    "MEDIUM",
    "MonotonicClock",
    "PRESETS",
    "PinConfig",
    "Preset",
    "SOFT",
    "ScaledMonotonicClock",
    "TimerState",
    "format_duration",
    "get_preset",
]

__version__ = "0.1.0"
