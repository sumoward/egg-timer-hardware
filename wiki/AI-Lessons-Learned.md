# AI Lessons Learned — Egg, exactly — Raspberry Pi

## A simulator made timing and layout testable, not GPIO

A shared hardware interface let the agent use the same timer and event queue in the simulator and Pi driver. Inspecting the simulator output caught trim and border alignment errors that the initial tests missed. Checking snapshot line widths made those failures cheap to catch. The CI snapshot and Python 3.11–3.13 lint/test jobs passed on the merged [build PR](https://github.com/sumoward/egg-timer-hardware/pull/1); the final Devin Review reported no findings.

## The integration fixes were outside timer math

The PR commits widen the GPIO buzzer's octave range to fit the 1046.5 Hz alarm and 1200 Hz chirp, fix systemd unit ordering and provide a writable `lgpio` runtime directory. They also correct Windows extended keys and POSIX escape handling in the simulator. The agent's original notes record another service gotcha: `ExecStart=` does not do shell-style `${VAR:-default}` expansion.

These fixes and checks are not bench evidence. Pi OS pin access, real buzzer output and I2C display legibility remain unverified on physical hardware.
