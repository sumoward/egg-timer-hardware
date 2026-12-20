# Setup and Build

Use Python 3.11+ and a virtual environment. From a cloned checkout:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
egg-timer-hw --mode simulator
```

On Raspberry Pi OS, follow the [wiring guide](https://github.com/sumoward/egg-timer-hardware/blob/master/docs/wiring.md) and [parts list](https://github.com/sumoward/egg-timer-hardware/blob/master/docs/bom.md). Install `.[pi]` for GPIO only, `.[pi,oled]` for SSD1306 OLED, or `.[pi,lcd]` for a supported LCD. Try `egg-timer-hw --mode pi` first, adding `--display oled` or `--display lcd` for the connected display. Use `--pin-config` for a custom BCM mapping.

After verifying the peripherals, use `deploy/egg-timer-hardware.service` for boot startup. Follow [the systemd installation steps](https://github.com/sumoward/egg-timer-hardware#3-auto-start-on-boot-systemd), including the checkout path expected by the unit.
