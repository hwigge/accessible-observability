from dataclasses import FrozenInstanceError

import pytest

from accobs.settings import SoundSettings


def test_defaults_and_frozen_contract():
    settings = SoundSettings()

    assert settings.base_frequency == 220.0
    assert settings.depth_step == 5
    assert settings.min_note == 0.08
    assert settings.max_note == 1.2
    assert settings.pan_range == 0.8
    assert settings.volume == 1.0
    assert settings.context_level == 0.25
    with pytest.raises(FrozenInstanceError):
        settings.volume = 0.5


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), 54, 881])
def test_rejects_invalid_root_pitch(value):
    with pytest.raises(ValueError, match="base_frequency"):
        SoundSettings(base_frequency=value)


@pytest.mark.parametrize("value", [55, 880])
def test_accepts_root_pitch_boundaries(value):
    assert SoundSettings(base_frequency=value).base_frequency == value


@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), float("-inf"), -1, 13, 1.5, True, False]
)
def test_rejects_invalid_depth_step(value):
    with pytest.raises(ValueError, match="depth_step"):
        SoundSettings(depth_step=value)


@pytest.mark.parametrize("value", [0, 12])
def test_accepts_depth_step_boundaries(value):
    assert SoundSettings(depth_step=value).depth_step == value


@pytest.mark.parametrize("field", ["min_note", "max_note", "pan_range", "volume", "context_level"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_nonfinite_values(field, value):
    with pytest.raises(ValueError, match=field):
        SoundSettings(**{field: value})


@pytest.mark.parametrize("value", [0.02, 2.0])
def test_accepts_min_note_boundaries(value):
    assert SoundSettings(min_note=value, max_note=max(value, 1.2)).min_note == value


@pytest.mark.parametrize("value", [0.02, 5.0])
def test_accepts_max_note_boundaries(value):
    assert SoundSettings(max_note=value, min_note=min(value, 0.08)).max_note == value


@pytest.mark.parametrize("field", ["min_note", "max_note"])
@pytest.mark.parametrize("value", [0.019, 5.001])
def test_rejects_out_of_range_note_values(field, value):
    with pytest.raises(ValueError, match=field):
        SoundSettings(**{field: value})


@pytest.mark.parametrize("field", ["pan_range", "volume", "context_level"])
@pytest.mark.parametrize("value", [-0.01, 1.01])
def test_rejects_out_of_range_unit_values(field, value):
    with pytest.raises(ValueError, match=field):
        SoundSettings(**{field: value})


def test_accepts_zero_and_one_for_unit_values():
    settings = SoundSettings(pan_range=0, volume=0, context_level=1)
    assert settings.pan_range == 0
    assert settings.volume == 0
    assert settings.context_level == 1


def test_rejects_minimum_greater_than_maximum():
    with pytest.raises(ValueError, match="max_note"):
        SoundSettings(min_note=1.0, max_note=0.5)
