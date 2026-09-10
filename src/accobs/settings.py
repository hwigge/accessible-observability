"""Validated immutable sound parameters."""
from dataclasses import dataclass, field, fields
import math
from numbers import Real


def _finite_in_range(value: Real, field: str, minimum: float, maximum: float) -> None:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be a finite number")
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError):
        finite = False
    if not finite or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}")


def _parameter(default, minimum, maximum, label, suffix="", step=0.01,
               metavar="LEVEL"):
    return field(default=default, metadata={
        "minimum": minimum, "maximum": maximum, "label": label,
        "suffix": suffix, "step": step, "metavar": metavar,
    })


@dataclass(frozen=True, slots=True)
class SoundSettings:
    base_frequency: float = _parameter(
        220.0, 55.0, 880.0, "Base frequency (Hz)", " Hz", 1.0, "HZ")
    depth_step: int = _parameter(
        5, 0, 12, "Depth step (semitones)", " semitones", 1, "SEMITONES")
    min_note: float = _parameter(
        0.08, 0.02, 2.0, "Minimum note duration (s)", " s", 0.01, "SECONDS")
    max_note: float = _parameter(
        1.2, 0.02, 5.0, "Maximum note duration (s)", " s", 0.01, "SECONDS")
    pan_range: float = _parameter(0.8, 0.0, 1.0, "Pan range", metavar="RANGE")
    volume: float = _parameter(1.0, 0.0, 1.0, "Volume")
    context_level: float = _parameter(0.25, 0.0, 1.0, "Context level")

    def __post_init__(self) -> None:
        for spec in NUMERIC_FIELDS:
            value = getattr(self, spec.name)
            minimum, maximum = spec.metadata["minimum"], spec.metadata["maximum"]
            if isinstance(spec.default, int):
                if (isinstance(value, bool) or not isinstance(value, int)
                        or not minimum <= value <= maximum):
                    raise ValueError(
                        f"{spec.name} must be an integer between {minimum} and {maximum}")
            else:
                _finite_in_range(value, spec.name, minimum, maximum)
        if self.min_note > self.max_note:
            raise ValueError("max_note must be greater than or equal to min_note")


# Dataclass fields carry the single definition of defaults and numeric bounds.
NUMERIC_FIELDS = fields(SoundSettings)
