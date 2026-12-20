# Wiring Guide — egg, exactly.

I designed the default BCM pin map so every button, LED, and buzzer pin stays clear of Raspberry Pi I2C1 (`GPIO 2` SDA and `GPIO 3` SCL). That lets you add an SSD1306 OLED or 16x2 I2C LCD without rewiring anything.

![Raspberry Pi wiring diagram](wiring-diagram.svg)

## Pinout Table

| Function | Component | BCM GPIO | Physical Pin | Wiring Notes |
| --- | --- | --- | --- | --- |
| Preset button | Tactile switch (NO) | GPIO 17 | Pin 11 | Other leg to GND; uses internal pull-up |
| Start / Pause button | Tactile switch (NO) | GPIO 27 | Pin 13 | Other leg to GND; uses internal pull-up |
| Ice Bath button | Tactile switch (NO) | GPIO 22 | Pin 15 | Other leg to GND; uses internal pull-up |
| Reset button | Tactile switch (NO) | GPIO 23 | Pin 16 | Other leg to GND; uses internal pull-up |
| Cooking LED (Amber) | 5 mm LED + 330 Ω resistor | GPIO 5 | Pin 29 | Anode (+) via 330 Ω to GPIO 5; cathode (-) to GND |
| Ice Bath LED (Blue) | 5 mm LED + 330 Ω resistor | GPIO 6 | Pin 31 | Anode (+) via 330 Ω to GPIO 6; cathode (-) to GND |
| Done LED (Green) | 5 mm LED + 330 Ω resistor | GPIO 13 | Pin 33 | Anode (+) via 330 Ω to GPIO 13; cathode (-) to GND |
| Alarm buzzer | Passive piezo buzzer | GPIO 18 | Pin 12 | Positive (+) to GPIO 18 (PWM0); negative (-) to GND |
| OLED / LCD SDA (optional) | SSD1306 128x64 or PCF8574 LCD | GPIO 2 | Pin 3 | I2C1 data |
| OLED / LCD SCL (optional) | SSD1306 128x64 or PCF8574 LCD | GPIO 3 | Pin 5 | I2C1 clock |
| Display VCC (optional) | SSD1306 OLED | 3.3 V | Pin 1 | Use 3.3 V for SSD1306; 5 V (Pin 2) if your 16x2 LCD requires 5 V (with level shifter) |
| Common Ground | All buttons, LEDs, buzzer, display | GND | Pins 6, 9, 14, 20, 30, 34 | Tie to breadboard GND rail |

## ASCII Wiring Diagram

```text
                    Raspberry Pi 40-Pin Header (3.3 V Logic)
                   ┌────────────────────────────────────────┐
   3.3V (Pin 1) ───┼──> OLED VCC                            │
  GPIO2 (Pin 3) ───┼──> OLED SDA (I2C1)                     │
  GPIO3 (Pin 5) ───┼──> OLED SCL (I2C1)       (Pin 6) GND ──┼──> Common GND Rail
                   │                                        │
 GPIO17 (Pin 11) ──┼──[ Preset Switch ]───────> GND         │
 GPIO27 (Pin 13) ──┼──[ Start/Pause Switch ]──> GND         │
 GPIO22 (Pin 15) ──┼──[ Ice Bath Switch ]─────> GND         │
                   │                        (Pin 12) GPIO18─┼──(+) [Passive Piezo] (-)──> GND
                   │                        (Pin 16) GPIO23─┼──[ Reset Switch ]─────────> GND
                   │                                        │
  GPIO5 (Pin 29) ──┼──[ 330 Ω ]──|>|──(Amber Cooking LED)───┼──> GND
  GPIO6 (Pin 31) ──┼──[ 330 Ω ]──|>|──(Blue Ice Bath LED)───┼──> GND
 GPIO13 (Pin 33) ──┼──[ 330 Ω ]──|>|──(Green Done LED)──────┼──> GND
                   └────────────────────────────────────────┘
```

## Electrical Notes

- **3.3 V logic only**: Never connect 5 V directly to a Raspberry Pi GPIO input pin.
- **Passive vs. active buzzer**: I use `gpiozero.TonalBuzzer` on `GPIO 18` to play distinct cooking-done tones (880 Hz / 1046.5 Hz) and an ice-bath triad (C5-E5-G5). That requires a **passive** piezo buzzer; an active buzzer only produces a single fixed pitch.
- **Internal pull-ups**: All four buttons are wired active-low to GND and rely on the Pi's internal pull-up resistors (`pull_up=True`) with a 50 ms software debounce (`bounce_time=0.05`).
- **Enabling I2C on Raspberry Pi OS**: Run `sudo raspi-config` -> **Interface Options** -> **I2C** -> **Enable**, then verify the display address with `i2cdetect -y 1` (typically `0x3c` for SSD1306 OLED or `0x27` for PCF8574 16x2 LCD).
- **Custom pin mapping**: Pass `--pin-config pins.json` to `egg-timer-hw` if your enclosure uses different BCM pins.
