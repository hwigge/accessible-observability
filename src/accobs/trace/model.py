"""Pure trace data model. No I/O, no audio, no Qt."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Span:
    span_id: str
    parent_id: str | None
    name: str
    service: str
    start_ns: int
    end_ns: int
    error: bool
    depth: int


@dataclass(frozen=True, slots=True)
class Trace:
    spans: tuple[Span, ...]

    @property
    def start_ns(self) -> int:
        return min(s.start_ns for s in self.spans)

    @property
    def end_ns(self) -> int:
        return max(s.end_ns for s in self.spans)

    def spans_at(self, t_ns: int) -> tuple[Span, ...]:
        return tuple(s for s in self.spans
                     if s.start_ns <= t_ns < s.end_ns)
