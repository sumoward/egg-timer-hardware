"""Unit tests for the deterministic egg timer state machine."""

from __future__ import annotations

import pytest

from egg_timer_hardware.clock import FakeClock
from egg_timer_hardware.hal import ButtonId, BuzzerPattern, LedId, LedMode
from egg_timer_hardware.presets import HARD, ICE_BATH_SECONDS, MEDIUM, SOFT
from egg_timer_hardware.state_machine import EggTimerStateMachine, TimerState, format_duration


def test_format_duration_uses_ceiling() -> None:
    assert format_duration(360.0) == "06:00"
    assert format_duration(359.01) == "06:00"
    assert format_duration(359.0) == "05:59"
    assert format_duration(60.0) == "01:00"
    assert format_duration(0.05) == "00:01"
    assert format_duration(0.0) == "00:00"
    assert format_duration(-5.0) == "00:00"


def test_initial_state_and_preset_cycling() -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock)

    assert sm.state == TimerState.READY
    assert sm.preset == SOFT
    assert sm.remaining_seconds == 360.0
    assert sm.hardware_output().buzzer == BuzzerPattern.SILENT
    assert all(mode == LedMode.OFF for mode in sm.hardware_output().leds.values())

    sm.press(ButtonId.PRESET)
    assert sm.preset == MEDIUM
    assert sm.remaining_seconds == 480.0

    sm.press(ButtonId.PRESET)
    assert sm.preset == HARD
    assert sm.remaining_seconds == 660.0

    sm.press(ButtonId.PRESET)
    assert sm.preset == SOFT
    assert sm.remaining_seconds == 360.0


def test_preset_button_ignored_while_cooking_or_paused() -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock, preset=MEDIUM)

    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.COOKING
    sm.press(ButtonId.PRESET)
    assert sm.preset == MEDIUM

    clock.advance(10.0)
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.PAUSED
    sm.press(ButtonId.PRESET)
    assert sm.preset == MEDIUM


def test_monotonic_deadline_has_no_drift_across_pauses_and_jitter() -> None:
    clock = FakeClock(initial=1000.0)
    sm = EggTimerStateMachine(clock=clock, preset=SOFT)

    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.COOKING

    # Irregular tick intervals
    for step in (0.37, 1.13, 18.5, 40.0):
        clock.advance(step)
        assert not sm.tick()
    assert sm.remaining_seconds == pytest.approx(300.0)

    # Pause for a long arbitrary wall time (10 minutes)
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.PAUSED
    clock.advance(600.0)
    assert not sm.tick()
    assert sm.remaining_seconds == pytest.approx(300.0)

    # Resume and finish remaining 300s
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.COOKING
    clock.advance(299.9)
    assert not sm.tick()
    assert sm.state == TimerState.COOKING
    assert sm.display_frame().formatted_time == "00:01"

    clock.advance(0.1)
    assert sm.tick()
    assert sm.state == TimerState.COOKING_DONE
    assert sm.remaining_seconds == 0.0
    assert sm.alarm_active is True


def test_ice_bath_never_auto_starts_after_cooking_completes() -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock, preset=SOFT)

    sm.press(ButtonId.START_PAUSE)
    clock.advance(SOFT.seconds)
    assert sm.tick() is True
    assert sm.state == TimerState.COOKING_DONE
    assert sm.hardware_output().buzzer == BuzzerPattern.COOKING_DONE_ALARM
    assert sm.hardware_output().leds[LedId.DONE] == LedMode.BLINK_FAST
    assert sm.hardware_output().leds[LedId.ICE_BATH] == LedMode.BLINK_SLOW

    # Even after waiting a long time, ice bath MUST NOT auto-start
    clock.advance(600.0)
    assert sm.tick() is False
    assert sm.state == TimerState.COOKING_DONE

    # Pressing Start/Pause silences the alarm without auto-starting ice bath
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.COOKING_DONE
    assert sm.alarm_active is False
    assert sm.hardware_output().buzzer == BuzzerPattern.SILENT

    # Only an explicit Ice Bath button press starts the 2-minute ice bath
    sm.press(ButtonId.ICE_BATH)
    assert sm.state == TimerState.ICE_BATH
    assert sm.remaining_seconds == pytest.approx(float(ICE_BATH_SECONDS))
    assert sm.hardware_output().leds[LedId.ICE_BATH] == LedMode.ON


def test_ice_bath_ignored_before_cooking_completes() -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock, preset=SOFT)

    sm.press(ButtonId.ICE_BATH)
    assert sm.state == TimerState.READY

    sm.press(ButtonId.START_PAUSE)
    sm.press(ButtonId.ICE_BATH)
    assert sm.state == TimerState.COOKING


def test_ice_bath_pause_resume_and_completion() -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock, preset=SOFT)

    sm.press(ButtonId.START_PAUSE)
    clock.advance(SOFT.seconds)
    sm.tick()
    sm.press(ButtonId.ICE_BATH)
    assert sm.state == TimerState.ICE_BATH

    clock.advance(45.0)
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.ICE_BATH_PAUSED
    assert sm.hardware_output().leds[LedId.ICE_BATH] == LedMode.BLINK_SLOW

    clock.advance(999.0)
    assert sm.remaining_seconds == pytest.approx(75.0)

    # Ice Bath button can also resume a paused ice bath
    sm.press(ButtonId.ICE_BATH)
    assert sm.state == TimerState.ICE_BATH

    clock.advance(75.0)
    assert sm.tick() is True
    assert sm.state == TimerState.ICE_BATH_DONE
    assert sm.hardware_output().leds[LedId.DONE] == LedMode.ON
    assert sm.hardware_output().buzzer == BuzzerPattern.ICE_BATH_DONE_CHIME

    # Pressing Start/Pause returns cleanly to READY
    sm.press(ButtonId.START_PAUSE)
    assert sm.state == TimerState.READY
    assert sm.remaining_seconds == float(SOFT.seconds)


@pytest.mark.parametrize("target_state", ["cooking", "paused", "cooking_done", "ice_bath"])
def test_reset_returns_to_ready_from_any_state(target_state: str) -> None:
    clock = FakeClock()
    sm = EggTimerStateMachine(clock=clock, preset=HARD)

    sm.press(ButtonId.START_PAUSE)
    if target_state == "paused":
        clock.advance(10.0)
        sm.press(ButtonId.START_PAUSE)
    elif target_state in ("cooking_done", "ice_bath"):
        clock.advance(HARD.seconds)
        sm.tick()
    if target_state == "ice_bath":
        sm.press(ButtonId.ICE_BATH)

    sm.press(ButtonId.RESET)
    assert sm.state == TimerState.READY
    assert sm.preset == HARD
    assert sm.remaining_seconds == float(HARD.seconds)
    assert sm.alarm_active is False
    assert sm.hardware_output().buzzer == BuzzerPattern.SILENT
