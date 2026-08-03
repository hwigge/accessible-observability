"""Pure mapping from spans to musical parameters. No audio, no Qt."""
import math
import zlib
from dataclasses import dataclass
from enum import IntEnum

from accobs.trace.model import Span, Trace

BASE_FREQ = 220.0
SEMITONES_PER_DEPTH = 5
MIN_NOTE_S = 0.08
MAX_NOTE_S = 1.2
_LOG_MIN_NS = 5.0   # 1e5 ns (0.1 ms) and below → MIN_NOTE_S
_LOG_MAX_NS = 9.0   # 1e9 ns (1 s) and above → MAX_NOTE_S
PAN_RANGE = 0.8


class Instrument(IntEnum):
    PLUCK = 0
    PAD = 1
    BELL = 2


@dataclass(frozen=True, slots=True)
class Note:
    span_id: str
    freq: float
    instrument: Instrument
    length_s: float
    pan: float
    error: bool


@dataclass(frozen=True, slots=True)
class Gesture:
    note: Note
    context: frozenset[Note]


def freq_for_depth(depth: int) -> float:
    return BASE_FREQ * 2 ** (depth * SEMITONES_PER_DEPTH / 12)


def instrument_for_service(service: str) -> Instrument:
    return Instrument(zlib.crc32(service.encode("utf-8")) % 3)


def note_length(duration_ns: int) -> float:
    if duration_ns <= 0:
        return MIN_NOTE_S
    log = math.log10(duration_ns)
    frac = (log - _LOG_MIN_NS) / (_LOG_MAX_NS - _LOG_MIN_NS)
    frac = min(max(frac, 0.0), 1.0)
    return MIN_NOTE_S + frac * (MAX_NOTE_S - MIN_NOTE_S)


def pan_for_span(span: Span, trace: Trace) -> float:
    total = trace.end_ns - trace.start_ns
    if total <= 0:
        return 0.0
    mid = (span.start_ns + span.end_ns) / 2
    rel = (mid - trace.start_ns) / total
    return -PAN_RANGE + 2 * PAN_RANGE * rel


def note_for_span(span: Span, trace: Trace) -> Note:
    return Note(
        span_id=span.span_id,
        freq=freq_for_depth(span.depth),
        instrument=instrument_for_service(span.service),
        length_s=note_length(span.end_ns - span.start_ns),
        pan=pan_for_span(span, trace),
        error=span.error,
    )


def notes_at(trace: Trace, t_ns: int) -> frozenset[Note]:
    return frozenset(note_for_span(s, trace) for s in trace.spans_at(t_ns))


def gesture_at(trace: Trace, focused: Span) -> Gesture:
    context = frozenset(
        note_for_span(s, trace) for s in trace.spans
        if s.span_id != focused.span_id
        and s.start_ns < focused.end_ns and focused.start_ns < s.end_ns)
    return Gesture(note=note_for_span(focused, trace), context=context)
