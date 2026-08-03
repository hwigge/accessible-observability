"""Pure focus state machine over the span tree. No Qt, no audio."""
from dataclasses import dataclass

from accobs.trace.model import Span, Trace


@dataclass(frozen=True, slots=True)
class Bump:
    reason: str


class Navigator:
    def __init__(self, trace: Trace) -> None:
        self._trace = trace
        self._focus = trace.roots()[0]

    @property
    def focus(self) -> Span:
        return self._focus

    def _move(self, target: Span | None, reason: str) -> Span | Bump:
        if target is None:
            return Bump(reason)
        self._focus = target
        return target

    def _siblings(self) -> tuple[Span, ...]:
        parent = self._focus.parent_id
        if parent is not None and parent in {s.span_id for s in self._trace.spans}:
            return self._trace.children_of(parent)
        return self._trace.roots()

    def next_sibling(self) -> Span | Bump:
        sibs = self._siblings()
        i = sibs.index(self._focus)
        return self._move(sibs[i + 1] if i + 1 < len(sibs) else None,
                          "no-next-sibling")

    def prev_sibling(self) -> Span | Bump:
        sibs = self._siblings()
        i = sibs.index(self._focus)
        return self._move(sibs[i - 1] if i > 0 else None, "no-prev-sibling")

    def first_child(self) -> Span | Bump:
        children = self._trace.children_of(self._focus.span_id)
        return self._move(children[0] if children else None, "no-children")

    def parent(self) -> Span | Bump:
        pid = self._focus.parent_id
        by_id = {s.span_id: s for s in self._trace.spans}
        return self._move(by_id.get(pid) if pid is not None else None, "no-parent")

    def next_chronological(self) -> Span | Bump:
        order = self._trace.chronological()
        i = order.index(self._focus)
        return self._move(order[i + 1] if i + 1 < len(order) else None,
                          "at-end")

    def prev_chronological(self) -> Span | Bump:
        order = self._trace.chronological()
        i = order.index(self._focus)
        return self._move(order[i - 1] if i > 0 else None, "at-start")

    def next_error(self) -> Span | Bump:
        order = self._trace.chronological()
        i = order.index(self._focus)
        rotated = order[i + 1:] + order[:i + 1]
        for s in rotated:
            if s.error:
                return self._move(s, "")
        return Bump("no-errors")

    def focus_on(self, span: Span) -> Span:
        self._focus = span
        return span

    def home(self) -> Span | Bump:
        return self._move(self._trace.roots()[0], "")

    def end(self) -> Span | Bump:
        return self._move(self._trace.chronological()[-1], "")
