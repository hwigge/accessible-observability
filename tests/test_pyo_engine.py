"""PyoEngine logic, verified against a fake pyo module (no audio hardware needed)."""
import sys

import pytest

from accobs.sound.engine import PyoEngine, _select_output_device
from accobs.sound.mapping import Gesture, Instrument, Note
from fake_pyo import FakePyo


def make_note(span_id: str, freq: float) -> Note:
    return Note(span_id=span_id, freq=freq, instrument=Instrument.PLUCK,
                length_s=0.3, pan=0.0, error=False)


@pytest.fixture
def fake_pyo(monkeypatch):
    fake = FakePyo()
    monkeypatch.setitem(sys.modules, "pyo", fake)
    return fake


@pytest.fixture
def engine_with_fake(fake_pyo):
    engine = PyoEngine()
    return engine, fake_pyo


def test_update_sustains_and_releases_instrument_voices(engine_with_fake):
    engine, fake = engine_with_fake
    n1 = make_note("a", freq=220.0)
    engine.update(frozenset({n1}))
    assert engine._playing["a"][0] == n1
    engine.update(frozenset())
    voice = engine._released[-1][1]
    assert voice._released is True          # InstrumentVoice.release() called


def test_changed_note_restarts_voice(engine_with_fake):
    engine, fake = engine_with_fake
    engine.update(frozenset({make_note("a", freq=220.0)}))
    first = engine._playing["a"][1]
    engine.update(frozenset({make_note("a", freq=440.0)}))
    assert engine._playing["a"][1] is not first


def test_unchanged_note_does_not_restart_voice(engine_with_fake):
    engine, fake = engine_with_fake
    n = make_note("a", freq=220.0)
    engine.update(frozenset({n}))
    first = engine._playing["a"][1]
    engine.update(frozenset({n}))  # identical note again
    assert engine._playing["a"][1] is first


def test_play_gesture_one_shot_plus_context(engine_with_fake):
    engine, fake = engine_with_fake
    g = Gesture(note=make_note("f", freq=293.66),
                context=frozenset({make_note("c", freq=220.0)}))
    engine.play(g)
    assert "f" not in engine._playing            # one-shot, not sustained
    assert "c" in engine._context                # context chord sustained
    engine.play(Gesture(note=make_note("g", freq=392.0), context=frozenset()))
    assert "c" not in engine._context            # previous context released


def test_stop_releases_playing_and_context_then_stops_server(engine_with_fake):
    engine, fake = engine_with_fake
    engine.update(frozenset({make_note("a", freq=220.0)}))
    engine.play(Gesture(note=make_note("f", freq=293.66),
                        context=frozenset({make_note("c", freq=220.0)})))
    playing_voice = engine._playing["a"][1]
    context_voice = engine._context["c"][1]

    engine.stop()

    assert playing_voice._released is True
    assert context_voice._released is True
    assert engine._playing == {}
    assert engine._context == {}
    assert engine._server.stopped is True


# -- _select_output_device: pure function, no fake pyo needed --

_DEVICE_NAMES = ["HDA Intel PCH: ALC1220 Analog (hw:0,0)", "pulse", "pipewire", "default"]
_DEVICE_INDEXES = [0, 1, 2, 18]


def test_select_prefers_pipewire_over_pulse_and_others():
    assert _select_output_device(None, _DEVICE_NAMES, _DEVICE_INDEXES) == 2


def test_select_returns_none_when_no_bridge_device_present():
    names = ["HDA Intel PCH: ALC1220 Analog (hw:0,0)", "default"]
    indexes = [0, 18]

    assert _select_output_device(None, names, indexes) is None


def test_select_env_digit_returns_that_index():
    assert _select_output_device("0", _DEVICE_NAMES, _DEVICE_INDEXES) == 0


def test_select_env_name_substring_resolves_case_insensitively():
    assert _select_output_device("PULSE", _DEVICE_NAMES, _DEVICE_INDEXES) == 1


def test_select_env_matching_nothing_raises():
    with pytest.raises(ValueError):
        _select_output_device("nonexistent", _DEVICE_NAMES, _DEVICE_INDEXES)


def test_engine_sets_output_device_before_boot_when_pipewire_present(monkeypatch, fake_pyo):
    monkeypatch.delenv("ACCOBS_AUDIO_DEVICE", raising=False)
    fake_pyo.pa_get_output_devices = lambda: (_DEVICE_NAMES, _DEVICE_INDEXES)

    engine = PyoEngine()

    assert engine._server.output_device == 2
    assert engine._server.calls == ["setOutputDevice", "boot"]
