"""Allow running the package via `python -m egg_timer_hardware`."""

from egg_timer_hardware.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
