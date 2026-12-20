"""Zero-hardware interactive terminal simulator for egg, exactly.

Runs on any Linux, macOS, or Windows machine with Python 3.11+ standard library only.
Simulates the 128x64 OLED display, 3 status LEDs, passive piezo buzzer, 4 tactile
buttons, and live BCM GPIO event transitions.
"""

from __future__ import annotations

import os
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import TextIO

from egg_timer_hardware.hal import (
    ButtonId,
    BuzzerPattern,
    DisplayFrame,
    HardwareOutput,
    LedId,
    LedMode,
    PinConfig,
)
from egg_timer_hardware.presets import PRESETS

# 5-row ASCII big digits for the simulated OLED countdown
_BIG_DIGITS: dict[str, tuple[str, str, str, str, str]] = {
    "0": (" ███ ", "█   █", "█   █", "█   █", " ███ "),
    "1": ("  █  ", " ██  ", "  █  ", "  █  ", " ███ "),
    "2": (" ███ ", "█   █", "  ██ ", " █   ", "█████"),
    "3": ("████ ", "    █", " ███ ", "    █", "████ "),
    "4": ("█   █", "█   █", "█████", "    █", "    █"),
    "5": ("█████", "█    ", "████ ", "    █", "████ "),
    "6": (" ███ ", "█    ", "████ ", "█   █", " ███ "),
    "7": ("█████", "   █ ", "  █  ", " █   ", " █   "),
    "8": (" ███ ", "█   █", " ███ ", "█   █", " ███ "),
    "9": (" ███ ", "█   █", " ████", "    █", " ███ "),
    ":": ("     ", "  █  ", "     ", "  █  ", "     "),
}

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_AMBER = "\033[33m"
_BLUE = "\033[36m"
_GREEN = "\033[32m"
_RED = "\033[31m"
_WHITE = "\033[97m"


@dataclass(frozen=True, slots=True)
class GpioEvent:
    """Single simulated GPIO pin transition logged by the simulator."""

    timestamp: str
    pin: int
    detail: str


def _style(text: str, code: str, *, color: bool) -> str:
    return f"{code}{text}{_RESET}" if color else text


def render_big_time(formatted_time: str) -> list[str]:
    """Render MM:SS as 5 fixed-width lines of crisp block characters."""
    rows = [""] * 5
    for idx_ch, ch in enumerate(formatted_time):
        glyph = _BIG_DIGITS.get(ch, ("     ",) * 5)
        sep = "  " if idx_ch < len(formatted_time) - 1 else ""
        for idx in range(5):
            rows[idx] += glyph[idx] + sep
    return rows


def _led_indicator(
    label: str,
    pin: int,
    mode: LedMode,
    led_color: str,
    *,
    blink_on: bool,
    color: bool,
) -> str:
    lit = mode == LedMode.ON or (mode in (LedMode.BLINK_SLOW, LedMode.BLINK_FAST) and blink_on)
    symbol = "●" if lit else "○"
    mode_tag = {
        LedMode.OFF: "OFF       ",
        LedMode.ON: "ON        ",
        LedMode.BLINK_SLOW: "BLINK SLOW",
        LedMode.BLINK_FAST: "BLINK FAST",
    }[mode]
    styled_dot = _style(symbol, _BOLD + led_color, color=color) if lit else _style(
        symbol, _DIM, color=color
    )
    return f"{styled_dot} {label:<8} (GPIO {pin:>2}) [{mode_tag}]"


def _buzzer_indicator(pin: int, pattern: BuzzerPattern, *, blink_on: bool, color: bool) -> str:
    if pattern == BuzzerPattern.COOKING_DONE_ALARM:
        badge = _style("♪ ALARM 880/1046Hz", _BOLD + _RED, color=color)
        wave = " ∿∿∿" if blink_on else "    "
        return f"BUZZER   (GPIO {pin:>2}) [{badge}{wave}]"
    if pattern == BuzzerPattern.ICE_BATH_DONE_CHIME:
        badge = _style("♪ CHIME C5-E5-G5  ", _BOLD + _GREEN, color=color)
        wave = " ∿∿ " if blink_on else "    "
        return f"BUZZER   (GPIO {pin:>2}) [{badge}{wave}]"
    return f"BUZZER   (GPIO {pin:>2}) [{_style('SILENT            ', _DIM, color=color)}]"


def render_ansi_screen(
    frame: DisplayFrame,
    output: HardwareOutput,
    pin_config: PinConfig,
    event_log: list[GpioEvent] | deque[GpioEvent],
    *,
    time_scale: float = 1.0,
    blink_on: bool = True,
    color: bool = True,
) -> str:
    """Render the full simulated Raspberry Pi bench as a fixed-width terminal frame."""
    inner_w = 68
    bar_w = 44
    filled = int(round(frame.progress * bar_w))
    bar = "█" * filled + "░" * (bar_w - filled)
    pct = int(round(frame.progress * 100))

    preset_pills: list[str] = []
    for preset in PRESETS:
        tag = f"{preset.name} {preset.minutes}m"
        if preset.id == frame.preset.id:
            preset_pills.append(_style(f"[{tag}]", _BOLD + _AMBER, color=color))
        else:
            preset_pills.append(_style(f" {tag} ", _DIM, color=color))
    presets_line = "   ".join(preset_pills)

    big_rows = render_big_time(frame.formatted_time)
    time_color = _WHITE
    if frame.state.value == "cooking":
        time_color = _AMBER
    elif frame.state.value in ("ice_bath", "ice_bath_paused"):
        time_color = _BLUE
    elif frame.state.value in ("cooking_done", "ice_bath_done"):
        time_color = _GREEN

    lines: list[str] = []
    top = "┌" + "─" * inner_w + "┐"
    mid = "├" + "─" * inner_w + "┤"
    bot = "└" + "─" * inner_w + "┘"

    header_left = f" {frame.title}  —  Raspberry Pi Hardware Simulator"
    header_right = f"Speed: {time_scale:g}x "
    header_pad = max(1, inner_w - len(header_left) - len(header_right))
    lines.append(top)
    lines.append(
        "│"
        + _style(header_left, _BOLD + _WHITE, color=color)
        + " " * header_pad
        + _style(header_right, _BLUE, color=color)
        + "│"
    )
    lines.append(mid)

    # Simulated 128x64 OLED display box
    oled_w = 56
    oled_pad = (inner_w - (oled_w + 2)) // 2
    pad_l = " " * oled_pad
    pad_r = " " * (inner_w - oled_pad - (oled_w + 2))

    lines.append("│" + pad_l + "╔" + "═" * oled_w + "╗" + pad_r + "│")
    oled_title = (
        f" SSD1306 OLED (I2C 0x{pin_config.oled_address:02X})   "
        f"STATE: {frame.state.value.upper()}"
    )
    lines.append(
        "│" + pad_l + "║" + f"{oled_title:<{oled_w}}"[:oled_w] + "║" + pad_r + "│"
    )
    lines.append("│" + pad_l + "╠" + "─" * oled_w + "╣" + pad_r + "│")

    # Presets row (visible width accounting for ANSI codes)
    plain_presets = "   ".join(
        f"[{p.name} {p.minutes}m]" if p.id == frame.preset.id else f" {p.name} {p.minutes}m "
        for p in PRESETS
    )
    p_left = max(0, (oled_w - len(plain_presets)) // 2)
    p_right = max(0, oled_w - p_left - len(plain_presets))
    lines.append(
        "│" + pad_l + "║" + " " * p_left + presets_line + " " * p_right + "║" + pad_r + "│"
    )
    lines.append("│" + pad_l + "║" + " " * oled_w + "║" + pad_r + "│")

    for row in big_rows:
        r_left = max(0, (oled_w - len(row)) // 2)
        r_right = max(0, oled_w - r_left - len(row))
        styled_row = _style(row, _BOLD + time_color, color=color)
        lines.append(
            "│" + pad_l + "║" + " " * r_left + styled_row + " " * r_right + "║" + pad_r + "│"
        )

    lines.append("│" + pad_l + "║" + " " * oled_w + "║" + pad_r + "│")
    bar_line = f" [{bar}] {pct:>3}% "
    b_left = max(0, (oled_w - len(bar_line)) // 2)
    b_right = max(0, oled_w - b_left - len(bar_line))
    lines.append("│" + pad_l + "║" + " " * b_left + bar_line + " " * b_right + "║" + pad_r + "│")

    status_centered = frame.status_line[: oled_w - 2].center(oled_w)
    hint_centered = frame.hint_line[: oled_w - 2].center(oled_w)
    lines.append(
        "│" + pad_l + "║" + _style(status_centered, _BOLD, color=color) + "║" + pad_r + "│"
    )
    lines.append(
        "│" + pad_l + "║" + _style(hint_centered, _DIM, color=color) + "║" + pad_r + "│"
    )
    lines.append("│" + pad_l + "╚" + "═" * oled_w + "╝" + pad_r + "│")
    lines.append(mid)

    # LEDs and piezo buzzer section
    led_cooking = _led_indicator(
        "COOKING", pin_config.led_cooking, output.leds[LedId.COOKING], _AMBER,
        blink_on=blink_on, color=color,
    )
    led_ice = _led_indicator(
        "ICE BATH", pin_config.led_ice_bath, output.leds[LedId.ICE_BATH], _BLUE,
        blink_on=blink_on, color=color,
    )
    led_done = _led_indicator(
        "DONE", pin_config.led_done, output.leds[LedId.DONE], _GREEN,
        blink_on=blink_on, color=color,
    )
    buzzer_str = _buzzer_indicator(
        pin_config.buzzer, output.buzzer, blink_on=blink_on, color=color
    )

    lines.append("│ " + _style("GPIO OUTPUTS", _BOLD, color=color) + " " * (inner_w - 13) + "│")
    # Pad lines cleanly based on unstyled visual widths
    plain_cooking = (
        f"● COOKING  (GPIO {pin_config.led_cooking:>2}) "
        f"[{output.leds[LedId.COOKING].value.upper():<10}]"
    )
    plain_ice = (
        f"● ICE BATH (GPIO {pin_config.led_ice_bath:>2}) "
        f"[{output.leds[LedId.ICE_BATH].value.upper():<10}]"
    )
    plain_done = (
        f"● DONE     (GPIO {pin_config.led_done:>2}) "
        f"[{output.leds[LedId.DONE].value.upper():<10}]"
    )
    lines.append("│   " + led_cooking + " " * max(1, inner_w - 3 - len(plain_cooking)) + "│")
    lines.append("│   " + led_ice + " " * max(1, inner_w - 3 - len(plain_ice)) + "│")
    lines.append("│   " + led_done + " " * max(1, inner_w - 3 - len(plain_done)) + "│")

    plain_buzzer_len = len(f"BUZZER   (GPIO {pin_config.buzzer:>2}) [SILENT            ]")
    if output.buzzer != BuzzerPattern.SILENT:
        plain_buzzer_len += 4
    lines.append("│   " + buzzer_str + " " * max(1, inner_w - 3 - plain_buzzer_len) + "│")
    lines.append(mid)

    # Tactile button controls
    ctrl1 = (
        f" [P] Preset (GPIO {pin_config.button_preset})   "
        f"[Space/S] Start/Pause (GPIO {pin_config.button_start_pause})"
    )
    ctrl2 = (
        f" [I] Ice Bath (GPIO {pin_config.button_ice_bath}) "
        f"[R] Reset (GPIO {pin_config.button_reset})   [+/-] Speed   [Q] Quit"
    )
    lines.append("│ " + _style("TACTILE BUTTONS", _BOLD, color=color) + " " * (inner_w - 16) + "│")
    lines.append("│" + f"{ctrl1:<{inner_w}}"[:inner_w] + "│")
    lines.append("│" + f"{ctrl2:<{inner_w}}"[:inner_w] + "│")
    lines.append(mid)

    # Live GPIO event log
    lines.append("│ " + _style("GPIO EVENT LOG", _BOLD, color=color) + " " * (inner_w - 15) + "│")
    recent = list(event_log)[-4:]
    if not recent:
        empty_msg = "  (ready — waiting for button press)"
        lines.append("│" + f"{empty_msg:<{inner_w}}"[:inner_w] + "│")
    else:
        for evt in recent:
            row_text = f"  {evt.timestamp}  GPIO {evt.pin:>2}  {evt.detail}"
            lines.append("│" + f"{row_text:<{inner_w}}"[:inner_w] + "│")
    for _ in range(max(0, 4 - max(1, len(recent)))):
        lines.append("│" + " " * inner_w + "│")

    lines.append(bot)
    return "\n".join(lines)


class TerminalSimulatorBackend:
    """Zero-hardware backend that renders GPIO state and OLED output to a terminal."""

    def __init__(
        self,
        pin_config: PinConfig | None = None,
        *,
        stream: TextIO | None = None,
        color: bool = True,
        clear_screen: bool = True,
        time_scale: float = 1.0,
    ) -> None:
        self._pins = pin_config if pin_config is not None else PinConfig()
        self._pins.validate(use_i2c=True)
        self._stream: TextIO = stream if stream is not None else sys.stdout
        self._color = color
        self._clear_screen = clear_screen
        self._time_scale = time_scale
        self._callback: Callable[[ButtonId], None] | None = None
        self._last_output = HardwareOutput(
            leds={
                LedId.COOKING: LedMode.OFF,
                LedId.ICE_BATH: LedMode.OFF,
                LedId.DONE: LedMode.OFF,
            },
            buzzer=BuzzerPattern.SILENT,
        )
        self._last_frame: DisplayFrame | None = None
        self._event_log: deque[GpioEvent] = deque(maxlen=50)
        self._render_count = 0

    @property
    def event_log(self) -> list[GpioEvent]:
        return list(self._event_log)

    @property
    def time_scale(self) -> float:
        return self._time_scale

    @time_scale.setter
    def time_scale(self, value: float) -> None:
        self._time_scale = value

    def _log_gpio(self, pin: int, detail: str) -> None:
        ts = time.strftime("%H:%M:%S")
        self._event_log.append(GpioEvent(timestamp=ts, pin=pin, detail=detail))

    def register_button_handler(self, callback: Callable[[ButtonId], None]) -> None:
        self._callback = callback

    def simulate_button_press(self, button: ButtonId) -> None:
        """Trigger a simulated physical button press and log the falling-edge GPIO event."""
        pin = self._pins.button_pins()[button]
        self._log_gpio(pin, f"FALLING EDGE -> BUTTON_{button.value.upper()}")
        if self._callback is not None:
            self._callback(button)

    def apply_output(self, output: HardwareOutput) -> None:
        led_pins = self._pins.led_pins()
        for led_id, mode in output.leds.items():
            if self._last_output.leds.get(led_id) != mode:
                self._log_gpio(
                    led_pins[led_id],
                    f"LED_{led_id.value.upper()} -> {mode.value.upper()}",
                )
        if self._last_output.buzzer != output.buzzer:
            self._log_gpio(self._pins.buzzer, f"PWM BUZZER -> {output.buzzer.value.upper()}")
        self._last_output = output

    def render_display(self, frame: DisplayFrame) -> None:
        self._last_frame = frame
        self._render_count += 1
        blink_on = (self._render_count % 2) == 1
        screen = render_ansi_screen(
            frame,
            self._last_output,
            self._pins,
            self._event_log,
            time_scale=self._time_scale,
            blink_on=blink_on,
            color=self._color,
        )
        if self._clear_screen:
            self._stream.write("\033[H\033[J")
        self._stream.write(screen + "\n")
        self._stream.flush()

    def chirp(self) -> None:
        self._log_gpio(self._pins.buzzer, "PWM CHIRP 1200Hz (40ms)")

    def close(self) -> None:
        if self._clear_screen:
            self._stream.write("\033[?25h")
            self._stream.flush()


def read_key_nonblocking(timeout: float = 0.1) -> str | None:
    """Read a single keypress without blocking across POSIX and Windows terminals."""
    if os.name == "nt":  # pragma: no cover - Windows-specific path
        import msvcrt

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\x00", "\xe0"):
                    # Only consume a trailing scan code if one is already buffered
                    # so a literal 'à' (U+00E0) does not block waiting for a second key.
                    if msvcrt.kbhit():
                        msvcrt.getwch()
                    return None
                return ch
            time.sleep(0.01)
        return None

    import select

    if not sys.stdin.isatty():
        time.sleep(timeout)
        return None

    fd = sys.stdin.fileno()
    ready, _, _ = select.select([fd], [], [], timeout)
    if ready:
        raw = os.read(fd, 1)
        if raw == b"\x1b":
            # Drain ANSI/xterm escape sequences (e.g. F1=\x1bOP, F3=\x1bOR) so their
            # trailing letters are not misread as single-key simulator commands.
            for _ in range(16):
                more, _, _ = select.select([fd], [], [], 0.005)
                if not more:
                    break
                os.read(fd, 1)
            return None
        return raw.decode("utf-8", errors="ignore") or None
    return None
