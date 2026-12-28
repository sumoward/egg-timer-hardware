# egg, exactly. — Raspberry Pi Hardware Timer

A Python 3.11+ Raspberry Pi GPIO kitchen egg timer with tactile buttons, status LEDs, a passive piezo buzzer, an optional I2C OLED or 16x2 LCD display, and a zero-hardware desktop/terminal simulator.

![egg, exactly. Raspberry Pi hardware simulator in ready state](https://raw.githubusercontent.com/sumoward/egg-timer-hardware/master/docs/hardware-ready.png)

## Egg Timing Presets

Built to match the rest of my **egg, exactly.** series for **large, fridge-cold eggs lowered into gentle boiling water**:

| Preset | Time | Yolk & Texture |
| --- | --- | --- |
| **Soft** | 6 minutes (`360 s`) | runny & golden |
| **Medium** | 8 minutes (`480 s`) | jammy centre |
| **Hard** | 11 minutes (`660 s`) | firm all the way |
| **Ice bath** | 2 minutes (`120 s`) | separately started by the user after cooking completes (never auto-started) |

All countdowns track absolute monotonic deadlines (`time.monotonic()`) so pauses, resumes, and loop jitter never accumulate drift.

## Quick Start — Zero-Hardware Simulator

You do not need a Raspberry Pi or any third-party packages to run the full state machine, simulated 128x64 OLED screen, LED/buzzer outputs, and live BCM GPIO event log on Linux, macOS, or Windows:

```bash
git clone https://github.com/sumoward/egg-timer-hardware.git
cd egg-timer-hardware
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .

# Launch the interactive terminal simulator
egg-timer-hw --mode simulator
```

Simulator controls:

- `P` — Preset (GPIO 17): cycle Soft -> Medium -> Hard while ready
- `Space` or `S` — Start / Pause (GPIO 27): start boiling, pause/resume, or silence the cooking alarm
- `I` — Ice Bath (GPIO 22): start the 2-minute ice bath after cooking completes
- `R` — Reset (GPIO 23): stop any alarm and return to ready
- `+` / `-` — Speed up or slow down simulated time (or pass `--time-scale 60` to test a full boil in seconds)
- `Q` — Quit

For non-interactive checks or headless terminals, render a single frame with:

```bash
egg-timer-hw --snapshot --snapshot-state cooking --preset medium
```

## Raspberry Pi Setup

### 1. Wire the Hardware

See the [Wiring Guide](docs/wiring.md), [SVG Wiring Diagram](docs/wiring-diagram.svg), and [Bill of Materials](docs/bom.md). The default BCM pin map keeps I2C1 (`GPIO 2` SDA / `GPIO 3` SCL) free for an optional OLED or LCD display.

### 2. Install on Raspberry Pi OS

```bash
git clone https://github.com/sumoward/egg-timer-hardware.git /opt/egg-timer-hardware
cd /opt/egg-timer-hardware
python3 -m venv .venv
.venv/bin/pip install -e ".[hardware]"   # gpiozero + lgpio + luma.oled + Pillow
```

Install only what you need:

- `pip install -e ".[pi]"` — buttons, LEDs, and passive piezo buzzer only (headless)
- `pip install -e ".[pi,oled]"` — adds SSD1306 128x64 I2C OLED support
- `pip install -e ".[pi,lcd]"` — adds HD44780 16x2 I2C LCD support (`RPLCD`)

Run interactively to verify wiring:

```bash
# Headless (LEDs + buzzer only)
.venv/bin/egg-timer-hw --mode pi

# With an SSD1306 128x64 I2C OLED at 0x3C
.venv/bin/egg-timer-hw --mode pi --display oled

# With a 16x2 I2C LCD at 0x27
.venv/bin/egg-timer-hw --mode pi --display lcd
```

Pass `--pin-config pins.json` if your enclosure uses custom BCM pin numbers.

### 3. Auto-Start on Boot (`systemd`)

I included a ready-to-use `systemd` service unit in [`deploy/egg-timer-hardware.service`](deploy/egg-timer-hardware.service):

```bash
sudo cp deploy/egg-timer-hardware.service /etc/systemd/system/
# Optional: override display or default preset in /etc/default/egg-timer-hardware
# echo -e "EGG_TIMER_DISPLAY=oled\nEGG_TIMER_PRESET=medium" | sudo tee /etc/default/egg-timer-hardware
sudo systemctl daemon-reload
sudo systemctl enable --now egg-timer-hardware.service
sudo journalctl -u egg-timer-hardware.service -f
```

## Development & Testing

```bash
pip install -e ".[dev]"
ruff check src tests
pytest -v
```

## Honest Platform Limitations

- **Hardware bench verification**: I tested the state machine, monotonic timing, simulator, CLI, and `RaspberryPiBackend` (with mocked `gpiozero` and mocked display adapters) in automated unit tests and CI. I have **not** yet bench-tested the `gpiozero` / `luma.oled` / `RPLCD` code paths against a physical Raspberry Pi breadboard, so pin-factory quirks (for example `lgpio` vs `RPi.GPIO` on specific Raspberry Pi OS releases) or I2C display contrast tweaks may need minor adjustment on real silicon.
- **Passive vs. active buzzer**: The multi-tone alarm and ice-bath chime require a **passive** piezo buzzer wired to a PWM-capable pin (`GPIO 18`). An active buzzer will not play distinct frequencies.
- **Simulator audio**: The terminal simulator visualizes the buzzer pattern and PWM frequency in the UI rather than synthesizing desktop audio.
- **Kitchen safety**: Keep the Raspberry Pi and breadboard away from boiling water and steam; use a splash-resistant enclosure and panel-mount buttons for permanent countertop use.

## Documentation

- Wiring guide: [`docs/wiring.md`](docs/wiring.md) and [`docs/wiring-diagram.svg`](docs/wiring-diagram.svg)
- Bill of Materials: [`docs/bom.md`](docs/bom.md)
- Wiki: https://github.com/sumoward/egg-timer-hardware/wiki
- AI lessons learned: [`wiki/AI-Lessons-Learned.md`](wiki/AI-Lessons-Learned.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Participation is covered by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). For security issues, see [SECURITY.md](SECURITY.md). For accessibility notes, see [ACCESSIBILITY.md](ACCESSIBILITY.md).

## Licence

MIT — see [LICENSE](LICENSE).
