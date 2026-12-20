"""Hardware abstraction layer (HAL) for buttons, LEDs, piezo buzzer, and displays."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from egg_timer_hardware.presets import Preset
    from egg_timer_hardware.state_machine import TimerState


class ButtonId(StrEnum):
    """Logical tactile buttons on the egg timer enclosure."""

    PRESET = "preset"
    START_PAUSE = "start_pause"
    ICE_BATH = "ice_bath"
    RESET = "reset"


class LedId(StrEnum):
    """Status LEDs indicating the active timer phase."""

    COOKING = "cooking"
    ICE_BATH = "ice_bath"
    DONE = "done"


class LedMode(StrEnum):
    """Output pattern for an individual LED."""

    OFF = "off"
    ON = "on"
    BLINK_SLOW = "blink_slow"
    BLINK_FAST = "blink_fast"


class BuzzerPattern(StrEnum):
    """Audio pattern for the passive piezo buzzer."""

    SILENT = "silent"
    COOKING_DONE_ALARM = "cooking_done_alarm"
    ICE_BATH_DONE_CHIME = "ice_bath_done_chime"


@dataclass(frozen=True, slots=True)
class PinConfig:
    """Raspberry Pi BCM GPIO pin assignments.

    Defaults leave I2C1 (GPIO 2 SDA / GPIO 3 SCL) free for an optional OLED or LCD.
    """

    button_preset: int = 17  # Physical pin 11
    button_start_pause: int = 27  # Physical pin 13
    button_ice_bath: int = 22  # Physical pin 15
    button_reset: int = 23  # Physical pin 16
    led_cooking: int = 5  # Physical pin 29 (Amber)
    led_ice_bath: int = 6  # Physical pin 31 (Blue)
    led_done: int = 13  # Physical pin 33 (Green)
    buzzer: int = 18  # Physical pin 12 (Hardware PWM0)
    i2c_port: int = 1
    oled_address: int = 0x3C
    lcd_address: int = 0x27
    bounce_time: float = 0.05

    def button_pins(self) -> dict[ButtonId, int]:
        return {
            ButtonId.PRESET: self.button_preset,
            ButtonId.START_PAUSE: self.button_start_pause,
            ButtonId.ICE_BATH: self.button_ice_bath,
            ButtonId.RESET: self.button_reset,
        }

    def led_pins(self) -> dict[LedId, int]:
        return {
            LedId.COOKING: self.led_cooking,
            LedId.ICE_BATH: self.led_ice_bath,
            LedId.DONE: self.led_done,
        }

    def validate(self, *, use_i2c: bool = False) -> None:
        """Validate BCM pin numbers and ensure there are no pin collisions."""
        named_pins = {
            "button_preset": self.button_preset,
            "button_start_pause": self.button_start_pause,
            "button_ice_bath": self.button_ice_bath,
            "button_reset": self.button_reset,
            "led_cooking": self.led_cooking,
            "led_ice_bath": self.led_ice_bath,
            "led_done": self.led_done,
            "buzzer": self.buzzer,
        }
        seen: dict[int, str] = {}
        for name, pin in named_pins.items():
            if not (0 <= pin <= 27):
                raise ValueError(f"{name} uses invalid BCM pin {pin}; expected 0..27.")
            if use_i2c and pin in (2, 3):
                raise ValueError(f"{name} cannot use GPIO {pin} when I2C1 (GPIO 2/3) is enabled.")
            if pin in seen:
                raise ValueError(f"Pin collision on GPIO {pin}: {seen[pin]} and {name}.")
            seen[pin] = name
        if self.bounce_time < 0:
            raise ValueError(f"bounce_time must be non-negative, got {self.bounce_time}.")


@dataclass(frozen=True, slots=True)
class DisplayFrame:
    """Platform-independent snapshot rendered by OLED, LCD, or terminal simulator."""

    title: str
    state: TimerState
    preset: Preset
    remaining_seconds: float
    total_seconds: int
    formatted_time: str
    status_line: str
    hint_line: str
    alarm_active: bool
    progress: float


@dataclass(frozen=True, slots=True)
class HardwareOutput:
    """Desired state of LEDs and piezo buzzer for the current timer state."""

    leds: dict[LedId, LedMode]
    buzzer: BuzzerPattern


class HardwareBackend(Protocol):
    """Interface implemented by both the Raspberry Pi driver and terminal simulator."""

    def register_button_handler(self, callback: Callable[[ButtonId], None]) -> None:
        """Register a callback invoked whenever a logical button is pressed."""
        ...

    def apply_output(self, output: HardwareOutput) -> None:
        """Update LEDs and passive piezo buzzer to match the desired output."""
        ...

    def render_display(self, frame: DisplayFrame) -> None:
        """Render the current timer frame to an attached display (or simulator screen)."""
        ...

    def chirp(self) -> None:
        """Emit a short tactile confirmation beep on button press (when not alarming)."""
        ...

    def close(self) -> None:
        """Release GPIO resources cleanly."""
        ...
