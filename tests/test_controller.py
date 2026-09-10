from accobs.scrub.controller import Controller
from accobs.settings import SoundSettings
from accobs.sound.engine import SilentEngine
from accobs.trace.model import Span, Trace


def make_trace():
    return Trace(spans=(
        Span(span_id="a", parent_id=None, name="root", service="s",
             start_ns=0, end_ns=100, error=False, depth=0),
        Span(span_id="b", parent_id="a", name="child", service="s",
             start_ns=200, end_ns=300, error=False, depth=1),
    ))


def test_move_pushes_voices_and_silence_in_gaps():
    engine = SilentEngine()
    ctl = Controller(make_trace(), engine)
    ctl.move(50)                       # inside span a
    assert {v.span_id for v in engine.updates[-1]} == {"a"}
    ctl.seek(150)                      # in the gap
    assert engine.updates[-1] == frozenset()
    ctl.seek(250)                      # inside span b
    assert {v.span_id for v in engine.updates[-1]} == {"b"}


def test_move_reports_edge_and_close_stops_engine():
    engine = SilentEngine()
    ctl = Controller(make_trace(), engine)
    assert ctl.move(10_000) is True
    assert ctl.move(-10) is False
    ctl.close()
    assert engine.stopped is True


def test_current_spans_matches_cursor():
    ctl = Controller(make_trace(), SilentEngine())
    ctl.seek(250)
    assert [s.name for s in ctl.current_spans()] == ["child"]


def make_trace_with_narrow_span():
    """A 1 ns span at 2500 inside a wider root, mirroring the
    checkout.json fraud-check span that a coarse slider step can skip."""
    return Trace(spans=(
        Span(span_id="root", parent_id=None, name="root", service="s",
             start_ns=1000, end_ns=9000, error=False, depth=0),
        Span(span_id="narrow", parent_id="root", name="fraud-check",
             service="s", start_ns=2500, end_ns=2501, error=False, depth=1),
    ))


def test_scrub_to_right_lands_on_skipped_span_start():
    engine = SilentEngine()
    ctl = Controller(make_trace_with_narrow_span(), engine)
    ctl.seek(2496)

    ctl.scrub_to(2504)                 # one slider step to the right

    assert ctl.cursor.pos_ns == 2500
    assert {v.span_id for v in engine.updates[-1]} == {"root", "narrow"}


def test_scrub_to_left_lands_on_last_instant_inside_skipped_span():
    engine = SilentEngine()
    ctl = Controller(make_trace_with_narrow_span(), engine)
    ctl.seek(2504)

    ctl.scrub_to(2496)                 # one slider step to the left

    assert ctl.cursor.pos_ns == 2500   # end_ns - 1
    assert {v.span_id for v in engine.updates[-1]} == {"root", "narrow"}


def test_scrub_to_with_no_boundary_in_between_behaves_like_seek():
    engine = SilentEngine()
    ctl = Controller(make_trace_with_narrow_span(), engine)
    ctl.seek(1500)

    ctl.scrub_to(1508)                 # no span boundary crossed

    assert ctl.cursor.pos_ns == 1508


def test_seek_jump_semantics_ignore_boundaries():
    engine = SilentEngine()
    ctl = Controller(make_trace_with_narrow_span(), engine)
    ctl.seek(2496)

    ctl.seek(2504)                     # e.g. a Page/Home/End jump

    assert ctl.cursor.pos_ns == 2504   # lands exactly on target, no snapping


def test_focus_seeks_and_plays_gesture_without_update():
    engine = SilentEngine()
    trace = make_trace()          # existing helper: spans a[0,100), b[200,300)
    ctl = Controller(trace, engine)
    n_updates = len(engine.updates)
    ctl.focus(trace.span("b"))
    assert ctl.cursor.pos_ns == 200
    assert len(engine.updates) == n_updates          # no update pushed
    assert len(engine.gestures) == 1
    assert engine.gestures[-1].note.span_id == "b"


def test_bump_ticks_the_engine_without_moving_the_cursor():
    engine = SilentEngine()
    ctl = Controller(make_trace(), engine)
    ctl.seek(50)

    ctl.bump()

    assert engine.bumps == 1
    assert ctl.cursor.pos_ns == 50
    assert len(engine.gestures) == 0


def test_settings_change_mapping_without_moving_cursor():
    engine = SilentEngine()
    ctl = Controller(make_trace(), engine, SoundSettings(base_frequency=110))
    ctl.seek(50)
    position = ctl.cursor.pos_ns

    ctl.set_settings(SoundSettings(base_frequency=440))
    ctl.seek(position)

    assert ctl.cursor.pos_ns == position
    assert next(iter(engine.updates[-1])).freq == 440.0
