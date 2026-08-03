"""Pure mapping from spans under the cursor to synth voice parameters."""
import zlib
from dataclasses import dataclass

from accobs.trace.model import Trace

BASE_FREQ = 220.0
SEMITONES_PER_DEPTH = 5  # a perfect fourth per call-tree level
N_TIMBRES = 4


@dataclass(frozen=True, slots=True)
class Voice:
    span_id: str
    freq: float
    timbre: int
    error: bool


def freq_for_depth(depth: int) -> float:
    return BASE_FREQ * 2 ** (depth * SEMITONES_PER_DEPTH / 12)


def timbre_for_service(service: str) -> int:
    return zlib.crc32(service.encode("utf-8")) % N_TIMBRES


def voices_at(trace: Trace, t_ns: int) -> frozenset[Voice]:
    return frozenset(
        Voice(span_id=s.span_id,
              freq=freq_for_depth(s.depth),
              timbre=timbre_for_service(s.service),
              error=s.error)
        for s in trace.spans_at(t_ns)
    )
