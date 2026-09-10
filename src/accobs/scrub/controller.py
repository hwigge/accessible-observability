"""Wires cursor movement and focus changes to an Engine.

Scrub mode drives `engine.update` from the cursor; Navigate mode drives
`engine.play` from the focused span and `engine.bump` from a refused move.
"""
from accobs.scrub.cursor import Cursor
from accobs.settings import SoundSettings
from accobs.sound.engine import Engine
from accobs.sound.mapping import gesture_at, notes_at
from accobs.trace.model import Span, Trace


class Controller:
    def __init__(self, trace: Trace, engine: Engine,
                 settings: SoundSettings = SoundSettings()) -> None:
        self._trace = trace
        self._engine = engine
        self._settings = settings
        self.cursor = Cursor(start_ns=trace.start_ns, end_ns=trace.end_ns)

    @property
    def settings(self) -> SoundSettings:
        return self._settings

    def set_settings(self, settings: SoundSettings) -> None:
        self._settings = settings

    def move(self, delta_ns: int) -> bool:
        hit_edge = self.cursor.move(delta_ns)
        self._push()
        return hit_edge

    def seek(self, t_ns: int) -> None:
        self.cursor.seek(t_ns)
        self._push()

    def scrub_to(self, t_ns: int) -> None:
        """Seek toward t_ns, stopping at the first span boundary crossed.

        A fine scrub step must not silently jump over a span shorter than
        the step size; landing on the boundary keeps it audible.
        """
        t_prev = self.cursor.pos_ns
        if t_ns > t_prev:
            starts = [s.start_ns for s in self._trace.spans
                      if t_prev < s.start_ns <= t_ns]
            self.seek(min(starts) if starts else t_ns)
        elif t_ns < t_prev:
            ends = [s.end_ns for s in self._trace.spans
                    if t_ns < s.end_ns <= t_prev]
            self.seek(max(ends) - 1 if ends else t_ns)

    def current_spans(self) -> tuple[Span, ...]:
        return self._trace.spans_at(self.cursor.pos_ns)

    def focus(self, span: Span) -> None:
        self.cursor.seek(span.start_ns)
        self._engine.play(gesture_at(self._trace, span, self._settings))

    def bump(self) -> None:
        """A move that could not be made: tick, but do not move the cursor."""
        self._engine.bump()

    def close(self) -> None:
        self._engine.stop()

    def _push(self) -> None:
        self._engine.update(notes_at(self._trace, self.cursor.pos_ns,
                                     self._settings))
