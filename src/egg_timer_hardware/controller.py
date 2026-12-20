"""Thread-safe controller wiring EggTimerStateMachine to any HardwareBackend."""

from __future__ import annotations

import logging
import queue
import signal
import threading
from types import FrameType

from egg_timer_hardware.hal import (
    ButtonId,
    DisplayFrame,
    HardwareBackend,
    HardwareOutput,
)
from egg_timer_hardware.state_machine import EggTimerStateMachine

logger = logging.getLogger(__name__)


class EggTimerController:
    """Bridges hardware button interrupts, state machine ticks, and output updates.

    Button presses from GPIO interrupt threads are placed on a thread-safe queue
    and drained on the main loop so I2C displays and state transitions never race.
    """

    def __init__(
        self,
        machine: EggTimerStateMachine,
        backend: HardwareBackend,
    ) -> None:
        self._machine = machine
        self._backend = backend
        self._events: queue.SimpleQueue[ButtonId] = queue.SimpleQueue()
        self._last_output: HardwareOutput | None = None
        self._last_frame: DisplayFrame | None = None
        self._backend.register_button_handler(self.enqueue_button)

    @property
    def machine(self) -> EggTimerStateMachine:
        return self._machine

    @property
    def backend(self) -> HardwareBackend:
        return self._backend

    def enqueue_button(self, button: ButtonId) -> None:
        """Thread-safe entry point for GPIO button callbacks or keyboard input."""
        self._events.put(button)

    def step(self, *, force_render: bool = False) -> None:
        """Process queued button presses, advance the timer, and push hardware updates."""
        while True:
            try:
                button = self._events.get_nowait()
            except queue.Empty:
                break
            prev_state = self._machine.state
            new_state = self._machine.press(button)
            logger.debug("Button %s: %s -> %s", button.value, prev_state.value, new_state.value)
            if not self._machine.alarm_active:
                self._backend.chirp()

        self._machine.tick()

        output = self._machine.hardware_output()
        if force_render or output != self._last_output:
            self._backend.apply_output(output)
            self._last_output = output

        frame = self._machine.display_frame()
        if force_render or frame != self._last_frame:
            self._backend.render_display(frame)
            self._last_frame = frame

    def run(
        self,
        *,
        tick_interval: float = 0.1,
        stop_event: threading.Event | None = None,
    ) -> None:
        """Run the main event loop until interrupted or stop_event is set."""
        stop = stop_event if stop_event is not None else threading.Event()
        sigterm_received = False
        previous_sigterm = None

        def _handle_sigterm(_signum: int, _frame: FrameType | None) -> None:
            nonlocal sigterm_received
            sigterm_received = True

        if threading.current_thread() is threading.main_thread():
            previous_sigterm = signal.getsignal(signal.SIGTERM)
            signal.signal(signal.SIGTERM, _handle_sigterm)

        try:
            self.step(force_render=True)
            while not stop.is_set() and not sigterm_received:
                self.step()
                stop.wait(tick_interval)
        except KeyboardInterrupt:
            pass
        finally:
            if (
                threading.current_thread() is threading.main_thread()
                and previous_sigterm is not None
            ):
                signal.signal(signal.SIGTERM, previous_sigterm)
            self._backend.close()
