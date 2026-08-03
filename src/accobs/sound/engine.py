"""Engine seam: the only boundary the audio hardware sits behind."""
import logging
from typing import Protocol

from accobs.sound.mapping import Voice

logger = logging.getLogger(__name__)


class Engine(Protocol):
    def update(self, voices: frozenset[Voice]) -> None: ...
    def stop(self) -> None: ...


class SilentEngine:
    """Records updates instead of playing them. For tests and --silent."""

    def __init__(self) -> None:
        self.updates: list[frozenset[Voice]] = []
        self.stopped = False

    def update(self, voices: frozenset[Voice]) -> None:
        self.updates.append(voices)

    def stop(self) -> None:
        self.stopped = True


_VOICE_AMP = 0.15
_RAMP_S = 0.02
# LFO waveform types per timbre slot: triangle, saw-up, square, modulated sine
_LFO_TYPES = (3, 0, 2, 7)
_MINOR_SECOND = 2 ** (1 / 12)


class PyoEngine:
    """Real-time synthesis via pyo. Import cost and audio device are paid here only."""

    def __init__(self) -> None:
        # Deferred import: everything else in accobs must work without pyo installed.
        from pyo import LFO, Server, SigTo

        self._LFO, self._SigTo = LFO, SigTo
        self._server = Server(duplex=0).boot()
        self._server.start()
        self._playing: dict[str, tuple[object, ...]] = {}

    def update(self, voices) -> None:
        wanted = {v.span_id: v for v in voices}
        for span_id in list(self._playing):
            if span_id not in wanted:
                for node in self._playing.pop(span_id):
                    node.mul.value = 0  # ramp down via SigTo, then GC
        for span_id, v in wanted.items():
            if span_id not in self._playing:
                self._playing[span_id] = self._start_voice(v)

    def _start_voice(self, v) -> tuple[object, ...]:
        amp = self._SigTo(0, time=_RAMP_S)
        osc = self._LFO(freq=v.freq, type=_LFO_TYPES[v.timbre % len(_LFO_TYPES)],
                        sharp=0.6, mul=amp).out()
        amp.value = _VOICE_AMP
        nodes = [osc]
        if v.error:
            amp2 = self._SigTo(0, time=_RAMP_S)
            osc2 = self._LFO(freq=v.freq * _MINOR_SECOND,
                             type=_LFO_TYPES[v.timbre % len(_LFO_TYPES)],
                             sharp=0.6, mul=amp2).out()
            amp2.value = _VOICE_AMP * 0.7
            nodes.append(osc2)
        return tuple(nodes)

    def stop(self) -> None:
        logger.info("stopping audio server")
        self._playing.clear()
        self._server.stop()
