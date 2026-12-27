"""Pure mapping from spans to musical parameters. No audio, no Qt."""
import math
import zlib
from dataclasses import dataclass
from enum import IntEnum

from accobs.settings import SoundSettings
from accobs.trace.model import Span, Trace

_DEFAULT_SETTINGS = SoundSettings()
BASE_FREQ = _DEFAULT_SETTINGS.base_frequency
SEMITONES_PER_DEPTH = _DEFAULT_SETTINGS.depth_step
MIN_NOTE_S = _DEFAULT_SETTINGS.min_note
MAX_NOTE_S = _DEFAULT_SETTINGS.max_note
_LOG_MIN_NS = 5.0   # 1e5 ns (0.1 ms) and below → MIN_NOTE_S
_LOG_MAX_NS = 9.0   # 1e9 ns (1 s) and above → MAX_NOTE_S
PAN_RANGE = _DEFAULT_SETTINGS.pan_range
MAX_CONTEXT_VOICES = 8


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


def freq_for_depth(depth: int, settings: SoundSettings = _DEFAULT_SETTINGS) -> float:
    exponent = min(depth * settings.depth_step / 12,
                   math.log2(20_000 / settings.base_frequency))
    return min(20_000.0, max(20.0, settings.base_frequency * 2 ** exponent))


def instrument_for_service(service: str) -> Instrument:
    return Instrument(zlib.crc32(service.encode("utf-8")) % 3)


def note_length(duration_ns: int,
                settings: SoundSettings = _DEFAULT_SETTINGS) -> float:
    if duration_ns <= 0:
        return settings.min_note
    log = math.log10(duration_ns)
    frac = (log - _LOG_MIN_NS) / (_LOG_MAX_NS - _LOG_MIN_NS)
    frac = min(max(frac, 0.0), 1.0)
    return settings.min_note + frac * (settings.max_note - settings.min_note)


def pan_for_span(span: Span, trace: Trace,
                 settings: SoundSettings = _DEFAULT_SETTINGS) -> float:
    total = trace.end_ns - trace.start_ns
    if total <= 0:
        return 0.0
    mid = (span.start_ns + span.end_ns) / 2
    rel = (mid - trace.start_ns) / total
    return -settings.pan_range + 2 * settings.pan_range * rel


def note_for_span(span: Span, trace: Trace,
                  settings: SoundSettings = _DEFAULT_SETTINGS) -> Note:
    return Note(
        span_id=span.span_id,
        freq=freq_for_depth(span.depth, settings),
        instrument=instrument_for_service(span.service),
        length_s=note_length(span.end_ns - span.start_ns, settings),
        pan=pan_for_span(span, trace, settings),
        error=span.error,
    )


def notes_at(trace: Trace, t_ns: int,
             settings: SoundSettings = _DEFAULT_SETTINGS) -> frozenset[Note]:
    return frozenset(note_for_span(s, trace, settings)
                     for s in trace.spans_at(t_ns))


def context_gain(settings: SoundSettings, n: int) -> float:
    """Gain for each of a chord's n >= 1 voices. Keeps a chord from growing
    louder in step with its size; voices on the same pitch still add up
    louder than one."""
    return settings.volume * settings.context_level / math.sqrt(n)


def gesture_at(trace: Trace, focused: Span,
               settings: SoundSettings = _DEFAULT_SETTINGS) -> Gesture:
    """The focused note plus up to MAX_CONTEXT_VOICES overlapping spans:
    those sharing the most time with it, then earliest start, then span ID."""
    def rank(s: Span) -> tuple[int, int, str]:
        overlap = min(s.end_ns, focused.end_ns) - max(s.start_ns, focused.start_ns)
        return -overlap, s.start_ns, s.span_id

    overlapping = sorted(
        (s for s in trace.spans
         if s.span_id != focused.span_id
         and s.start_ns < focused.end_ns and focused.start_ns < s.end_ns),
        key=rank)
    context = frozenset(note_for_span(s, trace, settings)
                        for s in overlapping[:MAX_CONTEXT_VOICES])
    return Gesture(note=note_for_span(focused, trace, settings), context=context)
