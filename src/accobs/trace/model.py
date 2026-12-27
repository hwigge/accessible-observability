"""Pure trace data model. No I/O, no audio, no Qt."""
from dataclasses import dataclass
from functools import cached_property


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


@dataclass(frozen=True)
class Trace:
    spans: tuple[Span, ...]

    @cached_property
    def start_ns(self) -> int:
        return min(s.start_ns for s in self.spans)

    @cached_property
    def end_ns(self) -> int:
        return max(s.end_ns for s in self.spans)

    def spans_at(self, t_ns: int) -> tuple[Span, ...]:
        return tuple(s for s in self.spans
                     if s.start_ns <= t_ns < s.end_ns)

    @cached_property
    def _by_id(self) -> dict[str, Span]:
        return {s.span_id: s for s in self.spans}

    @cached_property
    def _children(self) -> dict[str | None, tuple[Span, ...]]:
        groups: dict[str | None, list[Span]] = {}
        for s in self.spans:
            parent = s.parent_id if s.parent_id in self._by_id else None
            groups.setdefault(parent, []).append(s)
        return {k: tuple(sorted(v, key=lambda s: (s.start_ns, s.span_id)))
                for k, v in groups.items()}

    def roots(self) -> tuple[Span, ...]:
        return self._children.get(None, ())

    def children_of(self, span_id: str) -> tuple[Span, ...]:
        return self._children.get(span_id, ())

    @cached_property
    def _chronological(self) -> tuple[Span, ...]:
        return tuple(sorted(self.spans, key=lambda s: (s.start_ns, s.span_id)))

    def chronological(self) -> tuple[Span, ...]:
        return self._chronological

    def span(self, span_id: str) -> Span:
        return self._by_id[span_id]
