"""Unit tests for the zero-hardware terminal simulator and CLI."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from egg_timer_hardware.cli import load_pin_config, main
from egg_timer_hardware.clock import FakeClock
from egg_timer_hardware.controller import EggTimerController
from egg_timer_hardware.drivers.simulator import TerminalSimulatorBackend
from egg_timer_hardware.hal import ButtonId, PinConfig
from egg_timer_hardware.presets import SOFT
from egg_timer_hardware.state_machine import EggTimerStateMachine, TimerState


def test_terminal_simulator_logs_gpio_events_and_renders() -> None:
    clock = FakeClock()
    stream = io.StringIO()
    backend = TerminalSimulatorBackend(
        pin_config=PinConfig(),
        stream=stream,
        color=False,
        clear_screen=False,
    )
    machine = EggTimerStateMachine(clock=clock, preset=SOFT)
    controller = EggTimerController(machine=machine, backend=backend)

    controller.step(force_render=True)
    backend.simulate_button_press(ButtonId.START_PAUSE)
    controller.step()

    assert machine.state == TimerState.COOKING
    output = stream.getvalue()
    assert "egg, exactly." in output
    assert "STATE: COOKING" in output
    assert "GPIO 27" in output
    assert "LED_COOKING -> ON" in output
    assert any("BUTTON_START_PAUSE" in evt.detail for evt in backend.event_log)


@pytest.mark.parametrize(
    "state_name",
    ["ready", "cooking", "paused", "cooking_done", "ice_bath", "ice_bath_done"],
)
def test_cli_snapshot_renders_every_state(
    state_name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main(
        [
            "--snapshot",
            "--snapshot-state",
            state_name,
            "--preset",
            "medium",
            "--no-color",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr().out
    assert "egg, exactly." in captured
    assert f"STATE: {state_name.upper()}" in captured
    # Verify every rendered box line has identical width (no broken borders)
    lines = [line for line in captured.splitlines() if line.strip()]
    widths = {len(line) for line in lines}
    assert len(widths) == 1


def test_load_pin_config_from_json(tmp_path: Path) -> None:
    cfg_path = tmp_path / "pins.json"
    cfg_path.write_text(json.dumps({"button_preset": 4, "buzzer": 19}), encoding="utf-8")
    pins = load_pin_config(str(cfg_path))
    assert pins.button_preset == 4
    assert pins.buzzer == 19
    assert pins.button_reset == 23
