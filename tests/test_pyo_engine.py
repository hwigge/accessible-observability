"""PyoEngine logic, verified against a fake pyo module (no audio hardware needed)."""
import sys

import pytest

from accobs.sound import engine as engine_mod
from accobs.settings import SoundSettings
from accobs.sound.engine import (_RELEASE_HOLD_S, PyoEngine, SilentEngine,
                                 _select_output_device)
from accobs.sound.mapping import Gesture, Instrument, Note, context_gain
from fake_pyo import FakePyo, FakeServer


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


def test_play_gives_each_context_voice_the_context_gain(fake_pyo):
    settings = SoundSettings(volume=0.6, context_level=0.5)
    engine = PyoEngine(settings)
    chord = frozenset(make_note(f"c{i}", 220.0 + i) for i in range(4))

    engine.play(Gesture(note=make_note("f", freq=293.66), context=chord))

    verbs = [node for _, voice in engine._context.values()
             for node in voice.nodes if node.kind == "Freeverb"]
    assert [v.kwargs["mul"] for v in verbs] == pytest.approx(
        [context_gain(settings, 4)] * 4)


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
    assert engine._server.shutdown_count == 1
    assert engine._server.booted == 0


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
    assert engine._server.shutdown_count == 1
    assert engine._server.booted == 0


def test_stop_waits_out_the_longest_release_tail(engine_with_fake, monkeypatch):
    """Cutting the server before the tails have run clicks on quit."""
    slept: list[float] = []
    monkeypatch.setattr(engine_mod.time, "monotonic", lambda: 1000.0)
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


def test_silent_engine_records_settings_and_clear_without_erasing_history():
    settings = SoundSettings(volume=0.4, context_level=0.8)
    engine = SilentEngine(settings)
    note = make_note("a", 220.0)

    engine.update(frozenset({note}))
    engine.play(Gesture(note=note, context=frozenset()))
    engine.clear()

    assert engine.settings == settings
    assert engine.updates[-2] == frozenset({note})
    assert engine.updates[-1] == frozenset()
    assert engine.gestures[-1].note == note


def test_configure_clears_audio_and_applies_volume_and_context_level(
        engine_with_fake, monkeypatch):
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _s: None)
    engine, fake = engine_with_fake
    old_note = make_note("old", 220.0)
    engine.update(frozenset({old_note}))
    old_voice = engine._playing["old"][1]

    settings = SoundSettings(volume=0.4, context_level=0.8)
    engine.configure(settings)

    assert engine.settings == settings
    assert old_voice._released is True
    assert engine._playing == {}
    engine.play(Gesture(note=make_note("focus", 293.66),
                        context=frozenset({make_note("context", 220.0)})))
    from fake_pyo import signal_gain
    outputs = [node for node in fake.created if node.outed]
    assert signal_gain(outputs[-1]) == pytest.approx(0.15 * 0.4 * 0.8)


def test_clear_releases_active_pools_and_retained_one_shots_without_shortening_tails(
        engine_with_fake, monkeypatch):
    engine, _ = engine_with_fake
    now = [1000.0]
    monkeypatch.setattr(engine_mod.time, "monotonic", lambda: now[0])
    engine.update(frozenset({make_note("sustain", 220.0)}))
    sustain_voice = engine._playing["sustain"][1]
    engine.play(Gesture(note=make_note("focus", 293.66),
                        context=frozenset({make_note("context", 220.0)})))
    engine.bump()
    retained = list(engine._released)
    voices = [voice for _, voice in retained]
    voices.extend([sustain_voice, engine._context["context"][1]])

    engine.clear()

    assert engine._playing == {}
    assert engine._context == {}
    assert all(voice._released for voice in voices)
    assert [voice for _, voice in engine._released[:len(retained)]] == [
        voice for _, voice in retained]
    assert all(expiry >= now[0] + voice.release_s
               for expiry, voice in engine._released)


def test_play_after_clear_still_creates_audio(engine_with_fake):
    engine, _ = engine_with_fake
    engine.clear()

    engine.play(Gesture(note=make_note("focus", 293.66), context=frozenset()))

    assert len(engine._released) == 1


def test_explicit_device_takes_precedence_over_environment(monkeypatch, fake_pyo):
    monkeypatch.setenv("ACCOBS_AUDIO_DEVICE", "pulse")
    fake_pyo.pa_get_output_devices = lambda: (_DEVICE_NAMES, _DEVICE_INDEXES)

    engine = PyoEngine(audio_device="0")

    assert engine._server.output_device == 0


def test_boot_failure_is_reported_and_cleans_up_server(monkeypatch, fake_pyo):
    servers = []

    class FailedBootServer(FakeServer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

        def boot(self):
            super().boot()
            self.booted = False
            return self

    fake_pyo.Server = FailedBootServer

    with pytest.raises(RuntimeError, match="boot"):
        PyoEngine()

    assert servers[0].shutdown_count == 0


def test_start_failure_is_reported_and_shuts_down_booted_server(fake_pyo):
    servers = []

    class FailedStartServer(FakeServer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

        def start(self):
            return self

    fake_pyo.Server = FailedStartServer

    with pytest.raises(RuntimeError, match="start"):
        PyoEngine()

    assert servers[0].shutdown_count == 1


def test_started_server_without_callback_progress_is_rejected(monkeypatch,
                                                               fake_pyo):
    servers = []

    class NoCallbackServer(FakeServer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

        def start(self):
            self.started = True
            self.current_time_samples = 0
            return self

    fake_pyo.Server = NoCallbackServer
    now = [0.0]
    monkeypatch.setattr(engine_mod.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(engine_mod.time, "sleep",
                        lambda seconds: now.__setitem__(0, now[0] + seconds))

    with pytest.raises(RuntimeError, match="callback"):
        PyoEngine()

    assert servers[0].shutdown_count == 1
    assert servers[0].booted == 0


def test_start_waits_until_callback_progresses(monkeypatch, fake_pyo):
    servers = []

    class DelayedCallbackServer(FakeServer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.current_time_samples = 0
            self.reads = 0
            servers.append(self)

        def getCurrentTimeInSamples(self):
            self.reads += 1
            if self.reads == 3:
                self.current_time_samples = 256
            return self.current_time_samples

    fake_pyo.Server = DelayedCallbackServer
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _seconds: None)

    engine = PyoEngine()

    assert servers[0].reads == 3
    engine.stop()


def test_stop_shutdown_runs_when_server_stop_raises(fake_pyo,
                                                     monkeypatch):
    servers = []

    class StopFailureServer(FakeServer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

        def stop(self):
            self.stop_count += 1
            raise RuntimeError("stop failed")

    fake_pyo.Server = StopFailureServer
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _seconds: None)
    engine = PyoEngine()

    with pytest.raises(RuntimeError, match="stop failed"):
        engine.stop()

    assert servers[0].shutdown_count == 1
    assert servers[0].booted == 0


def test_stop_is_idempotent_and_releases_all_voices(engine_with_fake,
                                                    monkeypatch):
    monkeypatch.setattr(engine_mod.time, "sleep", lambda _s: None)
    engine, _ = engine_with_fake
    engine.update(frozenset({make_note("sustain", 220.0)}))
    engine.play(Gesture(note=make_note("focus", 293.66),
                        context=frozenset({make_note("context", 220.0)})))

    engine.stop()
    engine.stop()

    assert engine._server.stop_count == 1
    assert engine._server.shutdown_count == 1
    assert engine._server.booted == 0
    assert engine._playing == {}
    assert engine._context == {}
    assert engine._released == []


@pytest.mark.parametrize("instrument", list(Instrument))
@pytest.mark.parametrize("error", [False, True])
@pytest.mark.parametrize("volume,context", [(0.5, 0.25), (0.4, 0.8), (0.0, 0.5), (1.0, 0.0)])
def test_master_and_context_gain_are_linear(fake_pyo, instrument, error, volume, context):
    from fake_pyo import signal_gain

    note = Note("focus", 220.0, instrument, 0.3, 0.0, error)
    background = Note("context", 220.0, instrument, 0.3, 0.0, error)
    engine = PyoEngine()
    engine.play(Gesture(note, frozenset()))
    baseline = [signal_gain(n) for n in fake_pyo.created if n.outed]
    excitation = [n.kwargs["mul"] for n in fake_pyo.created if n.kind == "Adsr"]
    fake_pyo.created.clear()
    engine.configure(SoundSettings(volume=volume, context_level=context))
    engine.play(Gesture(note, frozenset({background})))
    gains = [signal_gain(n) for n in fake_pyo.created if n.outed]
    assert [n.kwargs["mul"] for n in fake_pyo.created if n.kind == "Adsr"] == (
        excitation * 2)
    count = len(baseline)
    assert gains[:count] == pytest.approx([g * volume for g in baseline])
    assert gains[count:] == pytest.approx([g * volume * context for g in baseline])
    fake_pyo.created.clear()
    engine.update(frozenset({note}))
    assert [signal_gain(n) for n in fake_pyo.created if n.outed] == pytest.approx(
        [g * volume for g in baseline])


@pytest.mark.parametrize("cancel_after,close_after,expected", [
    (None, 0.0, 0.4), (0.0, 0.0, 0.4), (0.0, 0.15, 0.25),
    (0.0, 0.5, 0.0), (None, 7.0, 0.0),
])
def test_shutdown_waits_only_remaining_cancelled_tail(
        engine_with_fake, monkeypatch, cancel_after, close_after, expected):
    engine, _ = engine_with_fake
    now = [1000.0]
    slept = []
    monkeypatch.setattr(engine_mod.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(engine_mod.time, "sleep", slept.append)
    note = Note("long", 220.0, Instrument.PLUCK, 5.0, 0.0, False)
    engine.play(Gesture(note, frozenset()))
    if cancel_after is not None:
        now[0] += cancel_after
        engine.clear()
    now[0] = 1000.0 + close_after
    if cancel_after is not None:
        engine.clear()
    engine.stop()
    engine.stop()
    assert sum(slept) == pytest.approx(expected)
    assert engine._server.shutdown_count == 1


@pytest.mark.parametrize("volume", [1.0, 0.5, 0.0])
def test_bump_preserves_excitation_and_scales_output_once(fake_pyo, volume):
    from fake_pyo import signal_gain

    engine = PyoEngine(SoundSettings(volume=volume))
    engine.bump()
    assert [n.kwargs["mul"] for n in fake_pyo.created if n.kind == "Adsr"] == [
        1.0, 0.075]                            # fixed exciter, then amp once
    assert [signal_gain(n) for n in fake_pyo.created if n.outed] == pytest.approx(
        [0.075 * volume])
