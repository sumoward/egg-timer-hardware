"""Shared egg, exactly. timing presets for large, fridge-cold eggs."""

from __future__ import annotations

from dataclasses import dataclass

EGG_ASSUMPTION = "Large, fridge-cold eggs lowered into gentle boiling water"
ICE_BATH_SECONDS = 120


@dataclass(frozen=True, slots=True)
class Preset:
    """A boiling preset matching the shared egg, exactly. specification."""

    id: str
    name: str
    seconds: int
    description: str

    @property
    def minutes(self) -> int:
        return self.seconds // 60


SOFT = Preset(id="soft", name="Soft", seconds=360, description="runny & golden")
MEDIUM = Preset(id="medium", name="Medium", seconds=480, description="jammy centre")
HARD = Preset(id="hard", name="Hard", seconds=660, description="firm all the way")

PRESETS: tuple[Preset, ...] = (SOFT, MEDIUM, HARD)
_PRESETS_BY_ID: dict[str, Preset] = {preset.id: preset for preset in PRESETS}


def get_preset(preset_id: str) -> Preset:
    """Look up a preset by case-insensitive id (soft, medium, hard)."""
    key = preset_id.strip().lower()
    if key not in _PRESETS_BY_ID:
        valid = ", ".join(_PRESETS_BY_ID)
        raise ValueError(f"Unknown preset {preset_id!r}. Choose from: {valid}.")
    return _PRESETS_BY_ID[key]
