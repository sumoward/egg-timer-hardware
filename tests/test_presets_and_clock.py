"""Unit tests for presets, monotonic clocks, and BCM pin validation."""

from __future__ import annotations

import pytest

from egg_timer_hardware.clock import FakeClock, MonotonicClock, ScaledMonotonicClock
from egg_timer_hardware.hal import PinConfig
from egg_timer_hardware.presets import HARD, ICE_BATH_SECONDS, MEDIUM, PRESETS, SOFT, get_preset


def test_shared_preset_specification() -> None:
    assert SOFT.seconds == 360
    assert SOFT.minutes == 6
    assert SOFT.description == "runny & golden"

    assert MEDIUM.seconds == 480
    assert MEDIUM.minutes == 8
    assert MEDIUM.description == "jammy centre"

    assert HARD.seconds == 660
    assert HARD.minutes == 11
    assert HARD.description == "firm all the way"

    assert ICE_BATH_SECONDS == 120
    assert PRESETS == (SOFT, MEDIUM, HARD)


def test_get_preset_lookup() -> None:
    assert get_preset("soft") == SOFT
    assert get_preset("MEDIUM") == MEDIUM
    assert get_preset(" Hard ") == HARD
    with pytest.raises(ValueError, match="Unknown preset"):
        get_preset("poached")


def test_fake_clock_monotonicity() -> None:
    clock = FakeClock(10.0)
    assert clock.now() == 10.0
    assert clock.advance(5.5) == 15.5
    assert clock.set(20.0) == 20.0
    with pytest.raises(ValueError):
        clock.advance(-1.0)
    with pytest.raises(ValueError):
        clock.set(19.9)


def test_monotonic_and_scaled_clocks() -> None:
    mono = MonotonicClock()
    t0 = mono.now()
    t1 = mono.now()
    assert t1 >= t0

    scaled = ScaledMonotonicClock(scale=2.0)
    assert scaled.scale == 2.0
    v0 = scaled.now()
    scaled.set_scale(4.0)
    assert scaled.scale == 4.0
    assert scaled.now() >= v0

    with pytest.raises(ValueError):
        ScaledMonotonicClock(scale=0.0)
    with pytest.raises(ValueError):
        scaled.set_scale(-2.0)


def test_pin_config_validation() -> None:
    PinConfig().validate(use_i2c=True)

    with pytest.raises(ValueError, match="Pin collision"):
        PinConfig(button_preset=17, button_reset=17).validate()

    with pytest.raises(ValueError, match="invalid BCM pin"):
        PinConfig(buzzer=99).validate()

    with pytest.raises(ValueError, match="I2C1"):
        PinConfig(led_done=2).validate(use_i2c=True)

    # GPIO 2 is valid if I2C is not used
    PinConfig(led_done=2).validate(use_i2c=False)

    with pytest.raises(ValueError, match="bounce_time"):
        PinConfig(bounce_time=-0.1).validate()
