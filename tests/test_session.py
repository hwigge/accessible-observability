import pytest

from accobs.session import Session
from accobs.settings import SoundSettings
from accobs.sound.engine import SilentEngine
from accobs.trace.model import Span, Trace


def make_trace(root_id="root", child_id="child"):
    return Trace(spans=(
        Span(span_id=root_id, parent_id=None, name=root_id, service="svc",
             start_ns=100, end_ns=500, error=False, depth=0),
        Span(span_id=child_id, parent_id=root_id, name=child_id, service="svc",
             start_ns=200, end_ns=300, error=False, depth=1),
    ))


class CountingEngine(SilentEngine):
    def __init__(self):
        super().__init__()
        self.configure_calls = 0
        self.clear_calls = 0
        self.stop_calls = 0

    def configure(self, settings):
        self.configure_calls += 1
        super().configure(settings)

    def clear(self):
        self.clear_calls += 1
        super().clear()

    def stop(self):
        self.stop_calls += 1
        super().stop()


def test_session_configures_engine_and_starts_without_trace():
    engine = CountingEngine()
    settings = SoundSettings(base_frequency=440)

    session = Session(engine, settings)

    assert session.engine is engine
    assert session.settings is settings
    assert session.trace is None
    assert session.name is None
    assert session.controller is None
    assert session.navigator is None
    assert session.example_id is None
    assert engine.configure_calls == 1


def test_replace_keeps_engine_clears_audio_and_resets_active_state():
    engine = CountingEngine()
    settings = SoundSettings()
    session = Session(engine, settings)
    session.replace(make_trace("old", "old-child"), "Old")
    session.controller.focus(session.trace.span("old-child"))
    engine.gestures.clear()
    session.replace(make_trace("new", "new-child"), "New", example_id="new-example")

    assert session.engine is engine
    assert session.settings is settings
    assert session.trace.span("new").span_id == "new"
    assert session.name == "New"
    assert session.example_id == "new-example"
    assert session.navigator.focus.span_id == "new"
    assert session.controller.cursor.pos_ns == 100
    assert engine.clear_calls == 3
    assert engine.gestures == []


def test_apply_settings_preserves_focus_and_cursor():
    engine = CountingEngine()
    session = Session(engine, SoundSettings())
    session.replace(make_trace(), "Trace")
    session.navigator.focus_on(session.trace.span("child"))
    session.controller.focus(session.trace.span("child"))
    session.controller.seek(250)
    settings = SoundSettings(base_frequency=440, depth_step=12)

    session.apply_settings(settings)

    assert session.settings is settings
    assert session.controller.cursor.pos_ns == 250
    assert session.navigator.focus.span_id == "child"
    assert engine.settings is settings
    assert engine.configure_calls == 2


def test_preview_uses_current_focus_without_context():
    engine = SilentEngine()
    session = Session(engine, SoundSettings())
    session.replace(make_trace(), "Trace")
    session.navigator.focus_on(session.trace.span("child"))

    session.preview()

    assert engine.gestures[-1].note.span_id == "child"
    assert engine.gestures[-1].context == frozenset()


def test_silence_clears_and_preview_can_play_again():
    engine = CountingEngine()
    session = Session(engine, SoundSettings())
    session.replace(make_trace(), "Trace")
    session.preview()

    session.silence()
    assert engine.clear_calls == 4  # construction, replacement, preview, silence
    session.preview()
    assert engine.gestures[-1].note.span_id == "root"


def test_close_is_idempotent_and_does_not_use_controller_close():
    engine = CountingEngine()
    session = Session(engine, SoundSettings())
    session.replace(make_trace(), "Trace")

    session.close()
    session.close()

    assert engine.stop_calls == 1
    assert engine.stopped is True


def test_invalid_replacement_preserves_active_state_and_audio():
    engine = CountingEngine()
    session = Session(engine, SoundSettings())
    trace = make_trace()
    session.replace(trace, "Trace", example_id="trace")
    session.controller.seek(250)
    before_updates = list(engine.updates)
    before_gestures = list(engine.gestures)

    with pytest.raises(ValueError):
        session.replace(Trace(spans=()), "Invalid", example_id="invalid")

    assert session.trace is trace
    assert session.name == "Trace"
    assert session.example_id == "trace"
    assert session.navigator.focus.span_id == "root"
    assert session.controller.cursor.pos_ns == 250
    assert engine.updates == before_updates
    assert engine.gestures == before_gestures
