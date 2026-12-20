# AI Lessons Learned — egg-timer-hardware

Notes from building my Raspberry Pi GPIO egg timer and zero-hardware simulator with AI coding assistance.

## What Helped

- **Designing the hardware abstraction layer (HAL) first**: Separating `Clock`, `EggTimerStateMachine`, `HardwareBackend`, and `PinConfig` from `gpiozero` and `luma.oled` meant every timing invariant (monotonic deadlines, pause/resume without drift, and never auto-starting the ice bath) could be tested deterministically in under a second on any machine without a Raspberry Pi.
- **Queueing GPIO button callbacks onto the main loop**: `gpiozero` triggers `when_pressed` callbacks from background threads. Having the controller push `ButtonId` events onto a `queue.SimpleQueue` and drain them on the main loop eliminated race conditions on state updates and I2C display writes.
- **Zero-dependency terminal simulator with `--snapshot` mode**: Building a stdlib-only terminal simulator made it easy to exercise the exact same state machine and GPIO event log locally, and adding `--snapshot` turned visual layout verification into a fast automated test (checking uniform line widths across every timer state).
- **Inspecting real rendered output**: Running the simulator CLI and inspecting both raw text output and the rendered PNG screenshot immediately caught two layout glitches that unit tests alone missed at first: `rstrip()` on 5-line ASCII digits shifting centered rows, and a progress bar width that pushed the OLED right border out by one column.

## What Caught Me Out

- **`systemd` environment variable expansion**: I initially wrote `${EGG_TIMER_DISPLAY:-none}` inside `ExecStart=` in the `systemd` unit file. Unlike a POSIX shell, `systemd` does not support `:-` fallback syntax; fixing that meant declaring default `Environment=` lines before `EnvironmentFile=-/etc/default/egg-timer-hardware` and referencing `${EGG_TIMER_DISPLAY}` directly.
- **Python 3.11+ `StrEnum` linting**: `ruff`'s `UP042` rule flagged `class ButtonId(str, Enum)` in favour of `StrEnum`, which is cleaner and native to Python 3.11+.

## What I Would Do Differently Next Time

- **Add a physical Raspberry Pi smoke-test checklist before calling hardware support finished**: Mocked `gpiozero` tests prove the contract and wiring logic, but real breadboard testing is still needed to validate `lgpio` pin factory behaviour on Raspberry Pi OS Bookworm, buzzer volume, and SSD1306 font legibility from across a kitchen.
