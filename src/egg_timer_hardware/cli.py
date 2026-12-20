"""Command-line interface for egg, exactly. (Raspberry Pi hardware + simulator)."""

from __future__ import annotations

import argparse
import io
import json
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from egg_timer_hardware.clock import FakeClock, MonotonicClock, ScaledMonotonicClock
from egg_timer_hardware.controller import EggTimerController
from egg_timer_hardware.drivers.raspberry_pi import RaspberryPiBackend
from egg_timer_hardware.drivers.simulator import (
    TerminalSimulatorBackend,
    read_key_nonblocking,
    render_ansi_screen,
)
from egg_timer_hardware.hal import ButtonId, PinConfig
from egg_timer_hardware.presets import get_preset
from egg_timer_hardware.state_machine import EggTimerStateMachine

_KEY_TO_BUTTON: dict[str, ButtonId] = {
    "p": ButtonId.PRESET,
    "s": ButtonId.START_PAUSE,
    " ": ButtonId.START_PAUSE,
    "i": ButtonId.ICE_BATH,
    "r": ButtonId.RESET,
}


def load_pin_config(path: str | None) -> PinConfig:
    """Load optional JSON overrides for BCM pin numbers."""
    if path is None:
        return PinConfig()
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Pin config JSON must be an object mapping pin names to integers.")
    return PinConfig(**raw)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="egg-timer-hw",
        description=(
            "egg, exactly. — Raspberry Pi GPIO kitchen egg timer "
            "with zero-hardware terminal simulator."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("simulator", "pi"),
        default="simulator",
        help="Run in zero-hardware terminal simulator mode or real Raspberry Pi GPIO mode.",
    )
    parser.add_argument(
        "--preset",
        choices=("soft", "medium", "hard"),
        default="soft",
        help="Initial boiling preset (default: soft).",
    )
    parser.add_argument(
        "--display",
        choices=("none", "oled", "lcd"),
        default="none",
        help="Optional display attached in Raspberry Pi mode (default: none).",
    )
    parser.add_argument(
        "--time-scale",
        type=float,
        default=1.0,
        help="Clock speed multiplier for simulator mode (e.g. 60 runs 1 min/sec).",
    )
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="Render a single simulator frame to stdout and exit (no TTY required).",
    )
    parser.add_argument(
        "--snapshot-state",
        choices=("ready", "cooking", "paused", "cooking_done", "ice_bath", "ice_bath_done"),
        default="ready",
        help="Timer state to showcase when using --snapshot.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color codes in simulator output.",
    )
    parser.add_argument(
        "--pin-config",
        type=str,
        default=None,
        help="Path to JSON file overriding default Raspberry Pi BCM pin numbers.",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        default="INFO",
        help="Logging verbosity (default: INFO).",
    )
    return parser


def _run_snapshot(args: argparse.Namespace, pin_config: PinConfig) -> int:
    clock = FakeClock()
    preset = get_preset(args.preset)
    machine = EggTimerStateMachine(clock=clock, preset=preset)
    sink = io.StringIO()
    backend = TerminalSimulatorBackend(
        pin_config=pin_config,
        stream=sink,
        color=not args.no_color,
        clear_screen=False,
        time_scale=args.time_scale,
    )
    controller = EggTimerController(machine=machine, backend=backend)

    # Walk through real button presses and clock advances to reach the requested snapshot state
    target = args.snapshot_state
    controller.step()
    if target in ("cooking", "paused", "cooking_done", "ice_bath", "ice_bath_done"):
        backend.simulate_button_press(ButtonId.START_PAUSE)
        controller.step()
        clock.advance(min(75.0, preset.seconds / 2.0))
        controller.step()
    if target == "paused":
        backend.simulate_button_press(ButtonId.START_PAUSE)
        controller.step()
    elif target in ("cooking_done", "ice_bath", "ice_bath_done"):
        clock.advance(preset.seconds)
        controller.step()
    if target in ("ice_bath", "ice_bath_done"):
        backend.simulate_button_press(ButtonId.ICE_BATH)
        controller.step()
        clock.advance(35.0)
        controller.step()
    if target == "ice_bath_done":
        clock.advance(120.0)
        controller.step()

    # Render exactly one clean frame to stdout
    screen = render_ansi_screen(
        machine.display_frame(),
        machine.hardware_output(),
        pin_config,
        backend.event_log,
        time_scale=args.time_scale,
        blink_on=True,
        color=not args.no_color,
    )
    sys.stdout.write(screen + "\n")
    sys.stdout.flush()
    return 0


def _run_simulator(args: argparse.Namespace, pin_config: PinConfig) -> int:
    clock = ScaledMonotonicClock(scale=args.time_scale)
    machine = EggTimerStateMachine(clock=clock, preset=get_preset(args.preset))
    backend = TerminalSimulatorBackend(
        pin_config=pin_config,
        color=not args.no_color,
        clear_screen=True,
        time_scale=args.time_scale,
    )
    controller = EggTimerController(machine=machine, backend=backend)

    old_termios = None
    if os.name != "nt" and sys.stdin.isatty():
        import termios
        import tty

        old_termios = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())
        sys.stdout.write("\033[?25l")
        sys.stdout.flush()

    try:
        controller.step(force_render=True)
        while True:
            key = read_key_nonblocking(timeout=0.15)
            if key is not None:
                lower = key.lower()
                if lower in ("q", "\x03"):
                    break
                if lower in ("+", "="):
                    new_scale = min(120.0, clock.scale * 2.0)
                    clock.set_scale(new_scale)
                    backend.time_scale = new_scale
                    controller.step(force_render=True)
                    continue
                if lower in ("-", "_"):
                    new_scale = max(0.25, clock.scale / 2.0)
                    clock.set_scale(new_scale)
                    backend.time_scale = new_scale
                    controller.step(force_render=True)
                    continue
                if lower in _KEY_TO_BUTTON:
                    backend.simulate_button_press(_KEY_TO_BUTTON[lower])
            controller.step(force_render=True)
    except KeyboardInterrupt:
        pass
    finally:
        if old_termios is not None:
            import termios

            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_termios)
        backend.close()
    return 0


def _run_pi(args: argparse.Namespace, pin_config: PinConfig) -> int:
    machine = EggTimerStateMachine(clock=MonotonicClock(), preset=get_preset(args.preset))
    backend = RaspberryPiBackend(pin_config=pin_config, display_mode=args.display)
    controller = EggTimerController(machine=machine, backend=backend)
    controller.run(tick_interval=0.1)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    pin_config = load_pin_config(args.pin_config)

    if args.snapshot:
        return _run_snapshot(args, pin_config)
    if args.mode == "pi":
        return _run_pi(args, pin_config)
    return _run_simulator(args, pin_config)


if __name__ == "__main__":
    raise SystemExit(main())
