"""Raspberry Pi GPIO, piezo buzzer, and optional OLED/LCD display driver.

Optional runtime dependencies (install with `pip install "egg-timer-hardware[hardware]"`):
- gpiozero (+ lgpio on Raspberry Pi OS Bookworm / Pi 5)
- luma.oled + Pillow for SSD1306 128x64 I2C OLED displays
- RPLCD + smbus2 for HD44780 16x2 I2C character LCD displays
"""

from __future__ import annotations

import importlib
import logging
import threading
from collections.abc import Callable
from typing import Any, Literal, Protocol

from egg_timer_hardware.hal import (
    ButtonId,
    BuzzerPattern,
    DisplayFrame,
    HardwareOutput,
    LedId,
    LedMode,
    PinConfig,
)

logger = logging.getLogger(__name__)


class DisplayAdapter(Protocol):
    """Optional display output adapter attached to the Raspberry Pi."""

    def render(self, frame: DisplayFrame) -> None:
        ...

    def close(self) -> None:
        ...


class NullDisplayAdapter:
    """Headless display adapter that logs state transitions."""

    def __init__(self) -> None:
        self._last_line: str = ""

    def render(self, frame: DisplayFrame) -> None:
        line = f"{frame.state.value} | {frame.preset.name} | {frame.formatted_time}"
        if line != self._last_line:
            logger.info("Display: %s (%s)", line, frame.status_line)
            self._last_line = line

    def close(self) -> None:
        return None


class OledDisplayAdapter:
    """SSD1306 128x64 I2C OLED display adapter backed by luma.oled and Pillow."""

    def __init__(
        self,
        *,
        i2c_port: int = 1,
        address: int = 0x3C,
        device: Any | None = None,
    ) -> None:
        if device is not None:
            self._device = device
        else:
            try:
                serial_mod = importlib.import_module("luma.core.interface.serial")
                device_mod = importlib.import_module("luma.oled.device")
            except ImportError as exc:
                raise RuntimeError(
                    "OLED display requires luma.oled and Pillow. "
                    'Install with: pip install "egg-timer-hardware[oled]"'
                ) from exc
            serial = serial_mod.i2c(port=i2c_port, address=address)
            self._device = device_mod.ssd1306(serial, width=128, height=64)

        self._render_mod = importlib.import_module("luma.core.render")

    def render(self, frame: DisplayFrame) -> None:
        with self._render_mod.canvas(self._device) as draw:
            draw.text((0, 0), frame.title, fill="white")
            draw.text((84, 0), frame.preset.name[:6], fill="white")
            draw.line((0, 12, 127, 12), fill="white")
            draw.text((28, 18), frame.formatted_time, fill="white")
            # Progress bar
            draw.rectangle((0, 36, 127, 42), outline="white", fill="black")
            fill_width = int(125 * frame.progress)
            if fill_width > 0:
                draw.rectangle((1, 37, 1 + fill_width, 41), fill="white")
            draw.text((0, 45), frame.status_line[:21], fill="white")
            draw.text((0, 54), frame.hint_line[:21], fill="white")

    def close(self) -> None:
        if hasattr(self._device, "cleanup"):
            self._device.cleanup()


class LcdDisplayAdapter:
    """HD44780 16x2 I2C character LCD adapter backed by RPLCD."""

    def __init__(
        self,
        *,
        i2c_port: int = 1,
        address: int = 0x27,
        lcd: Any | None = None,
    ) -> None:
        if lcd is not None:
            self._lcd = lcd
        else:
            try:
                rplcd_i2c = importlib.import_module("RPLCD.i2c")
            except ImportError as exc:
                raise RuntimeError(
                    "LCD display requires RPLCD and smbus2. "
                    'Install with: pip install "egg-timer-hardware[lcd]"'
                ) from exc
            self._lcd = rplcd_i2c.CharLCD(
                i2c_expander="PCF8574",
                address=address,
                port=i2c_port,
                cols=16,
                rows=2,
            )

    def render(self, frame: DisplayFrame) -> None:
        line1 = f"{frame.preset.name:<10}{frame.formatted_time:>6}"[:16]
        line2 = frame.status_line[:16].ljust(16)
        self._lcd.home()
        self._lcd.write_string(f"{line1}\r\n{line2}")

    def close(self) -> None:
        if hasattr(self._lcd, "clear"):
            self._lcd.clear()
        if hasattr(self._lcd, "close"):
            self._lcd.close(clear=True)


class RaspberryPiBackend:
    """Real Raspberry Pi hardware backend using gpiozero.

    Supports:
    - 4 tactile buttons (active-low with internal pull-up resistors and debounce)
    - 3 status LEDs (Cooking amber, Ice Bath blue, Done green)
    - 1 passive piezo buzzer (PWM tonal alarm and chime)
    - Optional I2C OLED (SSD1306) or 16x2 LCD display
    """

    def __init__(
        self,
        pin_config: PinConfig | None = None,
        *,
        display_mode: Literal["none", "oled", "lcd"] = "none",
        gpiozero_module: Any | None = None,
        display_adapter: DisplayAdapter | None = None,
    ) -> None:
        self._pins = pin_config if pin_config is not None else PinConfig()
        self._pins.validate(use_i2c=(display_mode in ("oled", "lcd")))

        if gpiozero_module is not None:
            gpiozero = gpiozero_module
        else:
            try:
                gpiozero = importlib.import_module("gpiozero")
            except ImportError as exc:
                raise RuntimeError(
                    "Raspberry Pi mode requires gpiozero. "
                    'Install with: pip install "egg-timer-hardware[pi]" '
                    "or run with --mode simulator on non-Pi machines."
                ) from exc

        self._gpiozero = gpiozero
        self._callback: Callable[[ButtonId], None] | None = None

        self._buttons: dict[ButtonId, Any] = {}
        for button_id, pin in self._pins.button_pins().items():
            btn = gpiozero.Button(pin, pull_up=True, bounce_time=self._pins.bounce_time)
            btn.when_pressed = self._make_button_callback(button_id)
            self._buttons[button_id] = btn

        self._leds: dict[LedId, Any] = {
            led_id: gpiozero.LED(pin) for led_id, pin in self._pins.led_pins().items()
        }

        self._buzzer: Any = gpiozero.TonalBuzzer(self._pins.buzzer, octaves=2)
        self._buzzer_pattern = BuzzerPattern.SILENT
        self._buzzer_stop = threading.Event()
        self._buzzer_wakeup = threading.Event()
        self._buzzer_thread = threading.Thread(
            target=self._buzzer_worker,
            name="egg-timer-buzzer",
            daemon=True,
        )
        self._buzzer_thread.start()

        if display_adapter is not None:
            self._display: DisplayAdapter = display_adapter
        elif display_mode == "oled":
            self._display = OledDisplayAdapter(
                i2c_port=self._pins.i2c_port,
                address=self._pins.oled_address,
            )
        elif display_mode == "lcd":
            self._display = LcdDisplayAdapter(
                i2c_port=self._pins.i2c_port,
                address=self._pins.lcd_address,
            )
        else:
            self._display = NullDisplayAdapter()

    def _make_button_callback(self, button_id: ButtonId) -> Callable[[], None]:
        def _on_press() -> None:
            if self._callback is not None:
                self._callback(button_id)

        return _on_press

    def register_button_handler(self, callback: Callable[[ButtonId], None]) -> None:
        self._callback = callback

    def apply_output(self, output: HardwareOutput) -> None:
        for led_id, mode in output.leds.items():
            led = self._leds[led_id]
            if mode == LedMode.OFF:
                led.off()
            elif mode == LedMode.ON:
                led.on()
            elif mode == LedMode.BLINK_SLOW:
                led.blink(on_time=0.6, off_time=0.6, background=True)
            elif mode == LedMode.BLINK_FAST:
                led.blink(on_time=0.18, off_time=0.18, background=True)

        if output.buzzer != self._buzzer_pattern:
            self._buzzer_pattern = output.buzzer
            if output.buzzer == BuzzerPattern.SILENT:
                self._buzzer.stop()
            self._buzzer_wakeup.set()

    def render_display(self, frame: DisplayFrame) -> None:
        self._display.render(frame)

    def chirp(self) -> None:
        if self._buzzer_pattern != BuzzerPattern.SILENT:
            return
        try:
            self._buzzer.play(1200.0)
            threading.Timer(0.04, self._safe_stop_buzzer).start()
        except Exception:  # pragma: no cover - defensive against hardware quirks
            logger.debug("Ignoring buzzer chirp error", exc_info=True)

    def _safe_stop_buzzer(self) -> None:
        if self._buzzer_pattern == BuzzerPattern.SILENT:
            self._buzzer.stop()

    def _buzzer_worker(self) -> None:
        while not self._buzzer_stop.is_set():
            pattern = self._buzzer_pattern
            if pattern == BuzzerPattern.SILENT:
                self._buzzer_wakeup.wait(timeout=0.5)
                self._buzzer_wakeup.clear()
                continue

            if pattern == BuzzerPattern.COOKING_DONE_ALARM:
                tones = ((880.0, 0.16), (0.0, 0.08), (1046.5, 0.16), (0.0, 0.40))
            else:
                tones = (
                    (523.25, 0.14),
                    (659.25, 0.14),
                    (783.99, 0.24),
                    (0.0, 0.70),
                )

            for freq, duration in tones:
                if self._buzzer_stop.is_set() or self._buzzer_pattern != pattern:
                    break
                try:
                    if freq > 0.0:
                        self._buzzer.play(freq)
                    else:
                        self._buzzer.stop()
                except Exception:  # pragma: no cover - defensive against hardware quirks
                    logger.warning("Ignoring buzzer playback error for %s Hz", freq, exc_info=True)
                self._buzzer_stop.wait(timeout=duration)

            if self._buzzer_pattern == BuzzerPattern.SILENT:
                self._buzzer.stop()

    def close(self) -> None:
        self._buzzer_pattern = BuzzerPattern.SILENT
        self._buzzer_stop.set()
        self._buzzer_wakeup.set()
        self._buzzer_thread.join(timeout=1.0)
        self._buzzer.stop()
        if hasattr(self._buzzer, "close"):
            self._buzzer.close()
        for led in self._leds.values():
            led.off()
            if hasattr(led, "close"):
                led.close()
        for btn in self._buttons.values():
            if hasattr(btn, "close"):
                btn.close()
        self._display.close()
