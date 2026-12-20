# Testing

Install `.[dev]`, then run `ruff check src tests` and `pytest -v`. On Ubuntu, CI runs both for Python 3.11–3.13 and smoke-tests `egg-timer-hw --snapshot --snapshot-state cooking_done --no-color`. The suites cover timing, controller/CLI behavior, simulator rendering and a Pi backend with mocked GPIO and display adapters.

[Build PR #1](https://github.com/sumoward/egg-timer-hardware/pull/1) verified the simulator, not a physical board. A bench test still needs to cover each button, alert pitch and volume, OLED/LCD output and boot startup with the documented service unit.
