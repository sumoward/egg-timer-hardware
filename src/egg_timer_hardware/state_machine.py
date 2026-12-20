"""Deterministic egg timer state machine with monotonic deadline tracking."""

from __future__ import annotations

import math
from enum import StrEnum

from egg_timer_hardware.clock import Clock, MonotonicClock
from egg_timer_hardware.hal import (
    ButtonId,
    BuzzerPattern,
    DisplayFrame,
    HardwareOutput,
    LedId,
    LedMode,
)
from egg_timer_hardware.presets import ICE_BATH_SECONDS, PRESETS, SOFT, Preset, get_preset


class TimerState(StrEnum):
    """Lifecycle states for a single egg-boiling and optional ice-bath session."""

    READY = "ready"
    COOKING = "cooking"
    PAUSED = "paused"
    COOKING_DONE = "cooking_done"
    ICE_BATH = "ice_bath"
    ICE_BATH_PAUSED = "ice_bath_paused"
    ICE_BATH_DONE = "ice_bath_done"


def format_duration(seconds: float) -> str:
    """Format remaining seconds as MM:SS using ceiling so 00:00 means truly done."""
    clamped = max(0.0, float(seconds))
    whole = math.ceil(clamped)
    minutes, secs = divmod(whole, 60)
    return f"{minutes:02d}:{secs:02d}"


class EggTimerStateMachine:
    """State machine for egg, exactly.

    Key invariants:
    - Cooking and ice-bath countdowns track absolute monotonic deadlines so pauses
      and loop jitter never accumulate drift.
    - The 2-minute ice bath NEVER auto-starts when cooking finishes; the user must
      explicitly press the Ice Bath button after transferring eggs to cold water.
    """

    def __init__(self, clock: Clock | None = None, preset: Preset = SOFT) -> None:
        self._clock: Clock = clock if clock is not None else MonotonicClock()
        self._preset: Preset = preset
        self._state: TimerState = TimerState.READY
        self._deadline: float | None = None
        self._remaining_seconds: float = float(preset.seconds)
        self._total_seconds: int = preset.seconds
        self._alarm_active: bool = False

    @property
    def state(self) -> TimerState:
        return self._state

    @property
    def preset(self) -> Preset:
        return self._preset

    @property
    def alarm_active(self) -> bool:
        return self._alarm_active

    @property
    def total_seconds(self) -> int:
        return self._total_seconds

    @property
    def remaining_seconds(self) -> float:
        if self._state in (TimerState.COOKING, TimerState.ICE_BATH) and self._deadline is not None:
            return max(0.0, self._deadline - self._clock.now())
        return max(0.0, self._remaining_seconds)

    def select_preset(self, preset_id: str) -> Preset:
        """Select a preset directly when idle in READY state."""
        if self._state != TimerState.READY:
            raise RuntimeError(f"Cannot change preset while in state {self._state.value!r}.")
        self._preset = get_preset(preset_id)
        self._remaining_seconds = float(self._preset.seconds)
        self._total_seconds = self._preset.seconds
        return self._preset

    def tick(self) -> bool:
        """Advance time checks against the monotonic deadline.

        Returns True if the state transitioned on this tick.
        """
        if self._deadline is None:
            return False

        remaining = self._deadline - self._clock.now()
        if remaining > 0.0:
            self._remaining_seconds = remaining
            return False

        self._deadline = None
        self._remaining_seconds = 0.0
        self._alarm_active = True

        if self._state == TimerState.COOKING:
            # Never auto-start ice bath: wait for explicit user press.
            self._state = TimerState.COOKING_DONE
            return True
        if self._state == TimerState.ICE_BATH:
            self._state = TimerState.ICE_BATH_DONE
            return True
        return False

    def press(self, button: ButtonId) -> TimerState:
        """Handle a logical tactile button press and return the resulting state."""
        self.tick()

        if button == ButtonId.RESET:
            self._reset_to_ready()
            return self._state

        if button == ButtonId.PRESET:
            if self._state == TimerState.ICE_BATH_DONE:
                self._reset_to_ready()
                self._cycle_preset()
            elif self._state == TimerState.READY:
                self._cycle_preset()
            return self._state

        if button == ButtonId.START_PAUSE:
            self._handle_start_pause()
            return self._state

        if button == ButtonId.ICE_BATH:
            self._handle_ice_bath()
            return self._state

        raise ValueError(f"Unsupported button: {button!r}")

    def _cycle_preset(self) -> None:
        idx = PRESETS.index(self._preset)
        self._preset = PRESETS[(idx + 1) % len(PRESETS)]
        self._remaining_seconds = float(self._preset.seconds)
        self._total_seconds = self._preset.seconds

    def _handle_start_pause(self) -> None:
        now = self._clock.now()
        if self._state == TimerState.READY:
            self._total_seconds = self._preset.seconds
            self._remaining_seconds = float(self._preset.seconds)
            self._deadline = now + self._remaining_seconds
            self._alarm_active = False
            self._state = TimerState.COOKING
        elif self._state == TimerState.COOKING:
            self._remaining_seconds = self.remaining_seconds
            self._deadline = None
            self._state = TimerState.PAUSED
        elif self._state == TimerState.PAUSED:
            self._deadline = now + self._remaining_seconds
            self._state = TimerState.COOKING
        elif self._state == TimerState.COOKING_DONE:
            # Silence alarm without auto-starting the ice bath.
            self._alarm_active = False
        elif self._state == TimerState.ICE_BATH:
            self._remaining_seconds = self.remaining_seconds
            self._deadline = None
            self._state = TimerState.ICE_BATH_PAUSED
        elif self._state == TimerState.ICE_BATH_PAUSED:
            self._deadline = now + self._remaining_seconds
            self._state = TimerState.ICE_BATH
        elif self._state == TimerState.ICE_BATH_DONE:
            self._reset_to_ready()

    def _handle_ice_bath(self) -> None:
        now = self._clock.now()
        if self._state == TimerState.COOKING_DONE:
            self._total_seconds = ICE_BATH_SECONDS
            self._remaining_seconds = float(ICE_BATH_SECONDS)
            self._deadline = now + self._remaining_seconds
            self._alarm_active = False
            self._state = TimerState.ICE_BATH
        elif self._state == TimerState.ICE_BATH_PAUSED:
            self._deadline = now + self._remaining_seconds
            self._state = TimerState.ICE_BATH

    def _reset_to_ready(self) -> None:
        self._state = TimerState.READY
        self._deadline = None
        self._remaining_seconds = float(self._preset.seconds)
        self._total_seconds = self._preset.seconds
        self._alarm_active = False

    def hardware_output(self) -> HardwareOutput:
        """Compute desired LED modes and buzzer pattern for the current state."""
        leds: dict[LedId, LedMode] = {
            LedId.COOKING: LedMode.OFF,
            LedId.ICE_BATH: LedMode.OFF,
            LedId.DONE: LedMode.OFF,
        }
        buzzer = BuzzerPattern.SILENT

        if self._state == TimerState.COOKING:
            leds[LedId.COOKING] = LedMode.ON
        elif self._state == TimerState.PAUSED:
            leds[LedId.COOKING] = LedMode.BLINK_SLOW
        elif self._state == TimerState.COOKING_DONE:
            leds[LedId.DONE] = LedMode.BLINK_FAST
            leds[LedId.ICE_BATH] = LedMode.BLINK_SLOW
            if self._alarm_active:
                buzzer = BuzzerPattern.COOKING_DONE_ALARM
        elif self._state == TimerState.ICE_BATH:
            leds[LedId.ICE_BATH] = LedMode.ON
        elif self._state == TimerState.ICE_BATH_PAUSED:
            leds[LedId.ICE_BATH] = LedMode.BLINK_SLOW
        elif self._state == TimerState.ICE_BATH_DONE:
            leds[LedId.DONE] = LedMode.ON
            if self._alarm_active:
                buzzer = BuzzerPattern.ICE_BATH_DONE_CHIME

        return HardwareOutput(leds=leds, buzzer=buzzer)

    def display_frame(self) -> DisplayFrame:
        """Build a display snapshot suitable for OLED, LCD, or simulator output."""
        remaining = self.remaining_seconds
        formatted = format_duration(remaining)
        progress = (
            1.0 - (remaining / self._total_seconds) if self._total_seconds > 0 else 0.0
        )
        progress = min(1.0, max(0.0, progress))

        if self._state == TimerState.READY:
            status = f"{self._preset.name} ({self._preset.minutes}m) - {self._preset.description}"
            hint = "Start: boil  |  Preset: cycle"
        elif self._state == TimerState.COOKING:
            status = f"Cooking: {self._preset.name} ({self._preset.description})"
            hint = "Start: pause  |  Reset: cancel"
        elif self._state == TimerState.PAUSED:
            status = f"Paused: {self._preset.name}"
            hint = "Start: resume  |  Reset: cancel"
        elif self._state == TimerState.COOKING_DONE:
            status = "Eggs cooked! Move to ice bath"
            hint = "Press ICE BATH (2:00) to start"
        elif self._state == TimerState.ICE_BATH:
            status = "Ice bath: cooling (2:00)"
            hint = "Start: pause  |  Reset: cancel"
        elif self._state == TimerState.ICE_BATH_PAUSED:
            status = "Ice bath paused"
            hint = "Start/Ice: resume  |  Reset: cancel"
        else:
            status = "Ice bath done - ready to peel!"
            hint = "Press Start or Reset for next batch"

        return DisplayFrame(
            title="egg, exactly.",
            state=self._state,
            preset=self._preset,
            remaining_seconds=remaining,
            total_seconds=self._total_seconds,
            formatted_time=formatted,
            status_line=status,
            hint_line=hint,
            alarm_active=self._alarm_active,
            progress=progress,
        )
