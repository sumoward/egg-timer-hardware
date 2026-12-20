"""Unit tests for RaspberryPiBackend and display adapters using mock GPIO."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from egg_timer_hardware.clock import FakeClock
from egg_timer_hardware.controller import EggTimerController
from egg_timer_hardware.drivers.raspberry_pi import (
    LcdDisplayAdapter,
    NullDisplayAdapter,
    RaspberryPiBackend,
)
from egg_timer_hardware.hal import ButtonId, DisplayFrame, LedId, PinConfig
from egg_timer_hardware.presets import SOFT
from egg_timer_hardware.state_machine import EggTimerStateMachine, TimerState


class FakeButton:
    def __init__(self, pin: int, *, pull_up: bool = True, bounce_time: float = 0.05) -> None:
        self.pin = pin
        self.pull_up = pull_up
        self.bounce_time = bounce_time
        self.when_pressed: Any = None
        self.closed = False

    def trigger(self) -> None:
        if self.when_pressed is not None:
            self.when_pressed()

    def close(self) -> None:
        self.closed = True


class FakeLED:
    def __init__(self, pin: int) -> None:
        self.pin = pin
        self.state = "off"
        self.closed = False

    def on(self) -> None:
        self.state = "on"

    def off(self) -> None:
        self.state = "off"

    def blink(self, *, on_time: float, off_time: float, background: bool = True) -> None:
        self.state = f"blink:{on_time}:{off_time}:{background}"

    def close(self) -> None:
        self.closed = True


class FakeTonalBuzzer:
    def __init__(self, pin: int, *, octaves: int = 1) -> None:
        self.pin = pin
        self.octaves = octaves
        # Mirror gpiozero.TonalBuzzer default mid_tone=A4 (440 Hz) bounds
        self.min_freq = 440.0 / (2**octaves)
        self.max_freq = 440.0 * (2**octaves)
        self.played: list[float] = []
        self.stopped = 0
        self.closed = False

    def play(self, tone: float) -> None:
        freq = float(tone)
        if not (self.min_freq <= freq <= self.max_freq):
            raise ValueError(f"tone {freq} outside [{self.min_freq}, {self.max_freq}]")
        self.played.append(freq)

    def stop(self) -> None:
        self.stopped += 1

    def close(self) -> None:
        self.closed = True


class RecordingDisplay:
    def __init__(self) -> None:
        self.frames: list[DisplayFrame] = []
        self.closed = False

    def render(self, frame: DisplayFrame) -> None:
        self.frames.append(frame)

    def close(self) -> None:
        self.closed = True


def _make_fake_gpiozero() -> SimpleNamespace:
    return SimpleNamespace(
        Button=FakeButton,
        LED=FakeLED,
        TonalBuzzer=FakeTonalBuzzer,
    )


def test_raspberry_pi_backend_full_lifecycle_with_mock_gpio() -> None:
    clock = FakeClock()
    pins = PinConfig()
    display = RecordingDisplay()
    backend = RaspberryPiBackend(
        pin_config=pins,
        display_mode="none",
        gpiozero_module=_make_fake_gpiozero(),
        display_adapter=display,
    )
    machine = EggTimerStateMachine(clock=clock, preset=SOFT)
    controller = EggTimerController(machine=machine, backend=backend)

    try:
        controller.step(force_render=True)
        assert display.frames[-1].state == TimerState.READY

        # Verify buttons were registered with pull_up=True and debounce
        start_btn = backend._buttons[ButtonId.START_PAUSE]
        assert start_btn.pin == pins.button_start_pause
        assert start_btn.pull_up is True
        assert start_btn.bounce_time == pins.bounce_time

        # Simulate hardware button press -> Cooking LED turns on
        start_btn.trigger()
        controller.step()
        assert machine.state == TimerState.COOKING
        assert backend._leds[LedId.COOKING].state == "on"
        assert display.frames[-1].state == TimerState.COOKING

        # Advance to completion -> Done LED blinks fast, Ice Bath blinks slow
        clock.advance(SOFT.seconds)
        controller.step()
        assert machine.state == TimerState.COOKING_DONE
        assert backend._leds[LedId.DONE].state.startswith("blink:0.18")
        assert backend._leds[LedId.ICE_BATH].state.startswith("blink:0.6")

        # User explicitly presses Ice Bath button
        backend._buttons[ButtonId.ICE_BATH].trigger()
        controller.step()
        assert machine.state == TimerState.ICE_BATH
        assert backend._leds[LedId.ICE_BATH].state == "on"

        # Reset returns cleanly to READY
        backend._buttons[ButtonId.RESET].trigger()
        controller.step()
        assert machine.state == TimerState.READY
        assert all(led.state == "off" for led in backend._leds.values())
    finally:
        backend.close()

    assert display.closed is True
    assert backend._buzzer.closed is True
    assert all(btn.closed for btn in backend._buttons.values())
    assert all(led.closed for led in backend._leds.values())


def test_lcd_display_adapter_formats_16x2_screen() -> None:
    written: list[str] = []

    class FakeLcd:
        def __init__(self) -> None:
            self.cleared = False
            self.closed = False

        def home(self) -> None:
            return None

        def write_string(self, text: str) -> None:
            written.append(text)

        def clear(self) -> None:
            self.cleared = True

        def close(self, *, clear: bool = True) -> None:
            self.closed = clear

    fake_lcd = FakeLcd()
    adapter = LcdDisplayAdapter(lcd=fake_lcd)
    sm = EggTimerStateMachine(clock=FakeClock(), preset=SOFT)
    adapter.render(sm.display_frame())

    assert len(written) == 1
    line1, line2 = written[0].split("\r\n")
    assert len(line1) == 16
    assert len(line2) == 16
    assert "Soft" in line1
    assert "06:00" in line1

    adapter.close()
    assert fake_lcd.cleared is True
    assert fake_lcd.closed is True


def test_null_display_adapter_is_safe() -> None:
    adapter = NullDisplayAdapter()
    sm = EggTimerStateMachine(clock=FakeClock(), preset=SOFT)
    adapter.render(sm.display_frame())
    adapter.render(sm.display_frame())
    adapter.close()


def test_missing_gpiozero_raises_helpful_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail_import(name: str) -> Any:
        raise ImportError(f"No module named {name!r}")

    monkeypatch.setattr("importlib.import_module", _fail_import)
    with pytest.raises(RuntimeError, match="--mode simulator"):
        RaspberryPiBackend()
