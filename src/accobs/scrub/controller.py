"""Wires cursor movement to voice updates on an Engine."""
from accobs.scrub.cursor import Cursor
from accobs.sound.engine import Engine
from accobs.sound.mapping import voices_at
from accobs.trace.model import Span, Trace


class Controller:
    def __init__(self, trace: Trace, engine: Engine) -> None:
        self._trace = trace
        self._engine = engine
        self.cursor = Cursor(start_ns=trace.start_ns, end_ns=trace.end_ns)

    def move(self, delta_ns: int) -> bool:
        hit_edge = self.cursor.move(delta_ns)
        self._push()
        return hit_edge

    def seek(self, t_ns: int) -> None:
        self.cursor.seek(t_ns)
        self._push()

    def current_spans(self) -> tuple[Span, ...]:
        return self._trace.spans_at(self.cursor.pos_ns)

    def close(self) -> None:
        self._engine.stop()

    def _push(self) -> None:
        self._engine.update(voices_at(self._trace, self.cursor.pos_ns))
