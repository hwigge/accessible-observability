import time
import zlib

import pytest

from accobs.settings import SoundSettings
from accobs.sound.mapping import (MAX_NOTE_S, MIN_NOTE_S, Instrument, Note,
                                  context_gain, freq_for_depth, gesture_at,
                                  instrument_for_service, note_for_span,
                                  note_length, notes_at, pan_for_span)
from accobs.trace.model import Span, Trace


def make_span(sid, start, end, depth=0, service="svc", error=False, parent=None):
    return Span(span_id=sid, parent_id=parent, name=sid, service=service,
                start_ns=start, end_ns=end, error=error, depth=depth)


def test_freq_unchanged_from_v01():
    assert freq_for_depth(0) == 220.0
    assert abs(freq_for_depth(1) - 220.0 * 2 ** (5 / 12)) < 1e-9


def test_frequency_uses_changed_root_pitch_and_depth_step():
    settings = SoundSettings(base_frequency=440, depth_step=12)
    assert freq_for_depth(1, settings) == 880.0


def test_frequency_bounds_very_large_depth():
    frequency = freq_for_depth(10**9, SoundSettings(base_frequency=55))
    assert frequency == 20000.0
    assert frequency <= 20000.0


def test_mapping_uses_nondefault_settings_at_every_entry_point():
    settings = SoundSettings(
        base_frequency=110,
        depth_step=12,
        min_note=0.2,
        max_note=2.0,
        pan_range=0.4,
    )
    t = Trace(spans=(
        make_span("root", 0, 10**9, depth=0),
        make_span("child", 0, 10**8, depth=1, parent="root"),
    ))
    child = t.span("child")
    assert freq_for_depth(child.depth, settings) == 220.0
    assert note_length(10**5, settings) == 0.2
    assert note_length(10**9, settings) == 2.0
    assert pan_for_span(child, t, settings) == -0.36
    note = note_for_span(child, t, settings)
    assert note.freq == 220.0
    assert note.length_s == 1.55
    assert note.pan == -0.36
    active = {n.span_id: n for n in notes_at(t, 1, settings)}
    assert set(active) == {"root", "child"}
    assert active["child"].freq == 220.0
    assert active["child"].length_s == 1.55
    assert active["child"].pan == -0.36
    gesture = gesture_at(t, child, settings)
    assert gesture.note == note
    context = {n.span_id: n for n in gesture.context}
    assert set(context) == {"root"}
    assert context["root"].freq == 110.0
    assert context["root"].length_s == 2.0
    assert context["root"].pan == 0.0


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


# Focus 100..200 ns and eleven overlapping spans. The cap of 8 falls inside a
# tie: zz, y1 and y2 each share 50 ns with the focus. zz starts first though
# its ID sorts last, so it is kept only by the start tie-break; y1 then beats
# y2 on span ID. The tuple order defeats a stable sort that skips a tie-break.
_FOCUS = make_span("focus", 100, 200)
_CROWD = (
    make_span("y2", 150, 400),       # overlap 50, start 150
    make_span("long", 195, 5000),    # overlap 5: long span, short overlap
    make_span("y1", 150, 200),       # overlap 50, start 150
    make_span("z", 190, 195),        # overlap 5
    make_span("zz", 130, 180),       # overlap 50, start 130
    make_span("before", 0, 100),     # touches the focus: no overlap
    make_span("u", 100, 175),        # overlap 75
    make_span("t", 120, 200),        # overlap 80
    make_span("s", 115, 200),        # overlap 85
    make_span("after", 200, 300),    # touches the focus: no overlap
    make_span("r", 50, 190),         # overlap 90
    make_span("q", 105, 300),        # overlap 95
    make_span("p", 0, 1000),         # overlap 100
    _FOCUS,
)


def test_gesture_keeps_the_eight_spans_sharing_most_time_with_the_focus():
    t = Trace(spans=_CROWD)
    context = gesture_at(t, _FOCUS).context
    assert {n.span_id for n in context} == {"p", "q", "r", "s", "t", "u",
                                            "zz", "y1"}


def test_gesture_with_eight_overlapping_spans_keeps_them_all():
    t = Trace(spans=tuple(s for s in _CROWD
                          if s.span_id not in {"y2", "long", "z"}))
    kept = ("p", "q", "r", "s", "t", "u", "zz", "y1")
    assert gesture_at(t, _FOCUS).context == frozenset(
        note_for_span(t.span(sid), t) for sid in kept)


_ROOT = make_span("root", 0, 10**9)
# 4,000 nested spans: every one overlaps the root and is active at 5,000 ns.
# Each timing test builds its own Trace so no cached bounds carry over.
_LARGE_SPANS = (_ROOT,) + tuple(
    make_span(f"s{i:04d}", i, 10**9 - i, depth=1, parent="root")
    for i in range(1, 4000))


def test_gesture_at_is_fast_on_a_large_trace():
    t = Trace(spans=_LARGE_SPANS)
    started = time.perf_counter()
    gesture_at(t, _ROOT)
    elapsed_s = time.perf_counter() - started
    assert elapsed_s < 0.25


def test_notes_at_is_fast_with_every_span_under_the_playhead():
    """Scrub mode is uncapped: every note reads the trace bounds, so they
    must be cached rather than rescanned per note."""
    t = Trace(spans=_LARGE_SPANS)
    started = time.perf_counter()
    notes = notes_at(t, 5000)
    elapsed_s = time.perf_counter() - started
    assert len(notes) == 4000
    assert elapsed_s < 0.25


def test_context_gain_is_equal_power():
    settings = SoundSettings(volume=0.8, context_level=0.5)
    assert context_gain(settings, 1) == pytest.approx(0.4)
    assert context_gain(settings, 2) == pytest.approx(0.4 / 2 ** 0.5)
    assert context_gain(settings, 8) == pytest.approx(0.4 / 8 ** 0.5)
