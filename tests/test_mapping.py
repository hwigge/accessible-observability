import zlib

from accobs.sound.mapping import (N_TIMBRES, Voice, freq_for_depth,
                                  timbre_for_service, voices_at)
from accobs.trace.model import Span, Trace


def make_span(span_id, start, end, depth=0, service="svc", error=False):
    return Span(span_id=span_id, parent_id=None, name=span_id,
                service=service, start_ns=start, end_ns=end,
                error=error, depth=depth)


def test_freq_rises_a_fourth_per_depth():
    assert freq_for_depth(0) == 220.0
    assert abs(freq_for_depth(1) - 220.0 * 2 ** (5 / 12)) < 1e-9
    assert freq_for_depth(2) > freq_for_depth(1) > freq_for_depth(0)


def test_timbre_is_stable_and_bounded():
    t = timbre_for_service("payments")
    assert t == zlib.crc32(b"payments") % N_TIMBRES
    assert all(0 <= timbre_for_service(s) < N_TIMBRES
               for s in ("a", "frontend", "payments", "db"))


def test_voices_at_maps_active_spans():
    trace = Trace(spans=(
        make_span("root", 0, 100, depth=0, service="frontend"),
        make_span("child", 40, 60, depth=1, service="payments", error=True),
    ))
    voices = voices_at(trace, 50)
    assert voices == frozenset({
        Voice(span_id="root", freq=freq_for_depth(0),
              timbre=timbre_for_service("frontend"), error=False),
        Voice(span_id="child", freq=freq_for_depth(1),
              timbre=timbre_for_service("payments"), error=True),
    })
    assert voices_at(trace, 150) == frozenset()
