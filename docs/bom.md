# Bill of Materials (BOM)

Every component below is off-the-shelf and works on a solderless breadboard or inside a small kitchen enclosure. You can run the zero-hardware simulator on any computer before buying a single part.

## Core Build (Required for Raspberry Pi Mode)

| Qty | Part | Specification | Notes | Est. Cost (USD) |
| --- | --- | --- | --- | --- |
| 1 | Raspberry Pi | Pi Zero 2 W, Pi 3B+, Pi 4, or Pi 5 | Needs Raspberry Pi OS (Python 3.11+) | $15–$45 |
| 1 | Power supply | Official 5 V USB-C / micro-USB PSU | Match your Pi model | $8–$12 |
| 4 | Tactile push buttons | 6 mm or 12 mm normally-open (NO) | Preset, Start/Pause, Ice Bath, Reset | $1–$3 |
| 3 | 5 mm LEDs | 1 Amber/Yellow, 1 Blue, 1 Green | Cooking, Ice Bath, Done indicators | $1 |
| 3 | Resistors | 330 Ω, 1/4 W (5% or 1%) | One per LED for ~5 mA safe current | $1 |
| 1 | Passive piezo buzzer | 3.3 V / 5 V passive buzzer (e.g. KY-006) | Must be **passive** for multi-tone PWM | $1–$3 |
| 1 | Breadboard + jumper wires | 400-tie half-size breadboard, M-F / M-M jumpers | Or protoboard + 2x20 header for permanent build | $5–$8 |

## Optional Display (Pick One or Run Headless)

| Qty | Part | Specification | Driver Flag | Est. Cost (USD) |
| --- | --- | --- | --- | --- |
| 1 | 0.96" OLED display | SSD1306 128x64 I2C (3.3 V, addr `0x3C`) | `--display oled` | $4–$8 |
| 1 | 16x2 character LCD | HD44780 with PCF8574 I2C backpack (`0x27`) | `--display lcd` | $5–$9 |

## Optional Kitchen Enclosure

- Splash-resistant plastic project box (keep electronics away from steam and boiling water).
- Panel-mount 12 mm momentary push buttons for wet kitchen fingers.
