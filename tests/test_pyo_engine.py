"""PyoEngine logic, verified against a fake pyo module (no audio hardware needed)."""
import sys

import pytest

from accobs.sound import engine as engine_mod
from accobs.sound.engine import _RELEASE_HOLD_S, PyoEngine, _select_output_device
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


def test_update_releases_the_navigate_mode_context_chord(engine_with_fake):
    """Navigate -> Scrub. The spec has the chord sustain only until the next
    play/update; without this it drones under the entire scrub session."""
    engine, _ = engine_with_fake
    engine.play(Gesture(note=make_note("f", freq=293.66),
                        context=frozenset({make_note("c", freq=220.0)})))
    context_voice = engine._context["c"][1]

    engine.update(frozenset({make_note("s", freq=220.0)}))

    assert engine._context == {}
    assert context_voice._released is True
    assert "s" in engine._playing


def test_play_releases_the_scrub_mode_sustained_voices(engine_with_fake):
    """Scrub -> Navigate. A full-amplitude sustain must not survive the mode
    switch: Navigate mode never calls update(), so nothing else would end it."""
    engine, _ = engine_with_fake
    engine.update(frozenset({make_note("s", freq=220.0)}))
    scrub_voice = engine._playing["s"][1]

    engine.play(Gesture(note=make_note("f", freq=293.66),
                        context=frozenset({make_note("c", freq=220.0)})))

    assert engine._playing == {}
    assert scrub_voice._released is True
    assert "c" in engine._context


def test_bump_ticks_without_disturbing_either_pool(engine_with_fake):
    engine, _ = engine_with_fake
    engine.update(frozenset({make_note("s", freq=220.0)}))
    engine.play(Gesture(note=make_note("f", freq=293.66),
                        context=frozenset({make_note("c", freq=220.0)})))
    context_voice = engine._context["c"][1]
    n_released = len(engine._released)

    engine.bump()

    assert engine._context["c"][1] is context_voice
    assert context_voice._released is False
    assert len(engine._released) == n_released + 1


def test_released_voice_is_held_for_its_whole_envelope_tail(engine_with_fake,
                                                            monkeypatch):
    """The purge boundary. A voice dropped before its Adsr release has run
    is a hard cut to zero — dropping the last reference frees the pyo streams
    instantly, so the hold must outlast the instrument's own release time."""
    engine, _ = engine_with_fake
    now = [1000.0]
    monkeypatch.setattr(engine_mod.time, "monotonic", lambda: now[0])

    engine.update(frozenset({make_note("a", freq=220.0)}))   # PLUCK
    engine.update(frozenset())                               # release at 1000.0

    assert len(engine._released) == 1
    expiry, voice = engine._released[0]
    assert voice.release_s == pytest.approx(0.3)             # PLUCK Adsr release
    assert expiry == pytest.approx(1000.0 + voice.release_s + _RELEASE_HOLD_S)
    # the old flat 0.1 s hold expired mid-release; the tail must be covered
    assert expiry - 1000.0 > voice.release_s

    now[0] = 1000.0 + voice.release_s        # still inside the hold: kept
    engine._purge_released()
    assert engine._released == [(expiry, voice)]

    now[0] = expiry - 1e-9                   # last instant before expiry: kept
    engine._purge_released()
    assert engine._released == [(expiry, voice)]

    now[0] = expiry                          # `t > now` is strict: dropped
    engine._purge_released()
    assert engine._released == []


def test_stop_from_scrub_mode_releases_sustains_then_stops_server(
        engine_with_fake, monkeypatch):
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _s: None)
    engine, _ = engine_with_fake
    engine.update(frozenset({make_note("a", freq=220.0)}))
    playing_voice = engine._playing["a"][1]

    engine.stop()

    assert playing_voice._released is True
    assert engine._playing == {}
    assert engine._released == []
    assert engine._server.stopped is True


def test_stop_from_navigate_mode_releases_context_chord(engine_with_fake,
                                                        monkeypatch):
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _s: None)
    engine, _ = engine_with_fake
    engine.play(Gesture(note=make_note("f", freq=293.66),
                        context=frozenset({make_note("c", freq=220.0)})))
    context_voice = engine._context["c"][1]

    engine.stop()

    assert context_voice._released is True
    assert engine._context == {}
    assert engine._server.stopped is True


def test_stop_waits_out_the_longest_release_tail(engine_with_fake, monkeypatch):
    """Cutting the server before the tails have run clicks on quit."""
    slept: list[float] = []
    monkeypatch.setattr(engine_mod.time, "sleep", slept.append)
    engine, _ = engine_with_fake
    bell = Note(span_id="b", freq=220.0, instrument=Instrument.BELL,
                length_s=0.3, pan=0.0, error=False)
    engine.update(frozenset({bell}))                    # BELL release = 0.5 s

    engine.stop()

    assert slept == [pytest.approx(0.5 + _RELEASE_HOLD_S)]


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
