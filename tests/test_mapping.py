import zlib

from accobs.sound.mapping import (MAX_NOTE_S, MIN_NOTE_S, Instrument, Note,
                                  freq_for_depth, gesture_at,
                                  instrument_for_service, note_for_span,
                                  note_length, notes_at, pan_for_span)
from accobs.trace.model import Span, Trace


def make_span(sid, start, end, depth=0, service="svc", error=False, parent=None):
    return Span(span_id=sid, parent_id=parent, name=sid, service=service,
                start_ns=start, end_ns=end, error=error, depth=depth)


def test_freq_unchanged_from_v01():
    assert freq_for_depth(0) == 220.0
    assert abs(freq_for_depth(1) - 220.0 * 2 ** (5 / 12)) < 1e-9


def test_instrument_stable_and_bounded():
    assert instrument_for_service("payments") == Instrument(
        zlib.crc32(b"payments") % 3)
    assert all(instrument_for_service(s) in Instrument
               for s in ("a", "frontend", "db"))


def test_note_length_log_clamp():
    assert note_length(0) == MIN_NOTE_S
    assert note_length(10**5) == MIN_NOTE_S
    assert note_length(10**9) == MAX_NOTE_S
    assert note_length(10**12) == MAX_NOTE_S
    mid = note_length(10**7)               # halfway in log space
    assert MIN_NOTE_S < mid < MAX_NOTE_S
    assert abs(mid - (MIN_NOTE_S + (MAX_NOTE_S - MIN_NOTE_S) / 2)) < 1e-9


def test_pan_maps_midpoint():
    t = Trace(spans=(make_span("a", 0, 100), make_span("b", 90, 100)))
    assert pan_for_span(t.span("a"), t) == 0.0        # midpoint 50 of 0..100
    assert abs(pan_for_span(t.span("b"), t) - 0.72) < 1e-9  # mid 95 → 0.9 → 0.72


def test_note_for_span_wires_every_field():
    """Every sound in the app flows through this one function."""
    t = Trace(spans=(
        make_span("root", 0, 10**9, depth=0, service="frontend"),
        make_span("child", 0, 10**9, depth=1, service="payments", error=True,
                  parent="root"),
    ))
    assert note_for_span(t.span("child"), t) == Note(
        span_id="child",
        freq=freq_for_depth(1),
        instrument=instrument_for_service("payments"),
        length_s=MAX_NOTE_S,                   # 1 s duration → top of the clamp
        pan=0.0,                               # spans the whole trace → centre
        error=True,
    )


def test_notes_at_and_gesture():
    t = Trace(spans=(
        make_span("root", 0, 100, depth=0, service="frontend"),
        make_span("child", 40, 60, depth=1, service="payments", error=True,
                  parent="root"),
        make_span("later", 70, 90, depth=1, service="db", parent="root"),
    ))
    active = notes_at(t, 50)
    assert {n.span_id for n in active} == {"root", "child"}
    assert notes_at(t, 150) == frozenset()     # past the last span: silence
    g = gesture_at(t, t.span("child"))
    assert g.note.span_id == "child" and g.note.error is True
    assert {n.span_id for n in g.context} == {"root"}
    g2 = gesture_at(t, t.span("root"))
    assert {n.span_id for n in g2.context} == {"child", "later"}
