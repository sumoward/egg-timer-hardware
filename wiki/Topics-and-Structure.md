# Topics and Structure

`src/egg_timer_hardware/state_machine.py` handles the timer phases; `clock.py` supplies monotonic time. `hal.py` defines the button, light, buzzer and display interfaces. In `controller.py`, GPIO callbacks queue button events rather than changing state or writing the display on another thread.

The two backends sit under `drivers/`: `raspberry_pi.py` talks to GPIO and optional I2C libraries; `simulator.py` maps terminal keys to the same controller inputs and displays an OLED-style snapshot and GPIO event log. `cli.py` chooses the backend and handles configuration; `deploy/` contains the service file.
