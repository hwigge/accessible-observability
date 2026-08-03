from accobs.scrub.controller import Controller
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
