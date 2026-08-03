"""Engine seam: the only boundary the audio hardware sits behind."""
import logging
import os
import time
from typing import Protocol

from accobs.sound.mapping import Gesture, Note

logger = logging.getLogger(__name__)


class Engine(Protocol):
    def update(self, voices: frozenset[Note]) -> None: ...
    def play(self, gesture: Gesture) -> None: ...
    def stop(self) -> None: ...


class SilentEngine:
    """Records updates instead of playing them. For tests and --silent."""

    def __init__(self) -> None:
        self.updates: list[frozenset[Note]] = []
        self.gestures: list[Gesture] = []
        self.stopped = False

    def update(self, voices: frozenset[Note]) -> None:
        self.updates.append(voices)

    def play(self, gesture: Gesture) -> None:
        self.gestures.append(gesture)

    def stop(self) -> None:
        self.stopped = True


_VOICE_AMP = 0.15
_RAMP_S = 0.02
_RELEASE_HOLD_S = 0.1
# LFO waveform types per instrument slot: triangle, saw-up, square, modulated sine
_LFO_TYPES = (3, 0, 2, 7)
_MINOR_SECOND = 2 ** (1 / 12)
_PREFERRED_DEVICES = ("pipewire", "pulse")


def _select_output_device(env: str | None, names: list, indexes: list) -> int | None:
    """Pick a PortAudio output index.

    PortAudio's ALSA 'default' frequently fails to open under PipeWire;
    the 'pipewire'/'pulse' bridge devices are reliable and follow the
    system default sink. An ACCOBS_AUDIO_DEVICE value (index or name
    substring) overrides; None falls through to PortAudio's default.
    """
    if env is not None:
        if env.isdigit() and int(env) in indexes:
            return int(env)
        for name, index in zip(names, indexes):
            if env.lower() in name.lower():
                return index
        raise ValueError(
            f"ACCOBS_AUDIO_DEVICE={env!r} matches no output device: {list(names)}")
    for preferred in _PREFERRED_DEVICES:
        for name, index in zip(names, indexes):
            if name.strip().lower() == preferred:
                return index
    return None


class PyoEngine:
    """Real-time synthesis via pyo. Import cost and audio device are paid here only."""

    def __init__(self) -> None:
        # Deferred import: everything else in accobs must work without pyo installed.
        from pyo import LFO, Server, SigTo, pa_get_output_devices

        self._LFO, self._SigTo = LFO, SigTo
        self._server = Server(duplex=0)
        names, indexes = pa_get_output_devices()
        index = _select_output_device(os.environ.get("ACCOBS_AUDIO_DEVICE"), names, indexes)
        if index is not None:
            logger.info("selecting audio output device: %s", names[indexes.index(index)])
            self._server.setOutputDevice(index)
        self._server.boot()
        self._server.start()
        self._playing: dict[str, tuple[Note, tuple[object, ...]]] = {}
        self._released: list[tuple[float, tuple[object, ...]]] = []

    def update(self, voices: frozenset[Note]) -> None:
        now = time.monotonic()
        self._released = [(t, nodes) for t, nodes in self._released
                           if now - t < _RELEASE_HOLD_S]
        wanted = {v.span_id: v for v in voices}
        for span_id, (voice, nodes) in list(self._playing.items()):
            if span_id not in wanted or wanted[span_id] != voice:
                del self._playing[span_id]
                self._release(nodes)
        for span_id, v in wanted.items():
            if span_id not in self._playing:
                self._playing[span_id] = (v, self._start_voice(v))

    def _release(self, nodes: tuple[object, ...]) -> None:
        # Ramp amplitude to 0 via SigTo, but keep the nodes referenced for
        # _RELEASE_HOLD_S so the ramp finishes before pyo's refcounting
        # reclaims them (dropping the reference immediately would click).
        for node in nodes:
            node.mul.value = 0
        self._released.append((time.monotonic(), nodes))

    def _start_voice(self, v: Note) -> tuple[object, ...]:
        amp = self._SigTo(0, time=_RAMP_S)
        osc = self._LFO(freq=v.freq, type=_LFO_TYPES[int(v.instrument) % len(_LFO_TYPES)],
                        sharp=0.6, mul=amp).out()
        amp.value = _VOICE_AMP
        nodes = [osc]
        if v.error:
            amp2 = self._SigTo(0, time=_RAMP_S)
            osc2 = self._LFO(freq=v.freq * _MINOR_SECOND,
                             type=_LFO_TYPES[int(v.instrument) % len(_LFO_TYPES)],
                             sharp=0.6, mul=amp2).out()
            amp2.value = _VOICE_AMP * 0.7
            nodes.append(osc2)
        return tuple(nodes)

    def play(self, gesture: Gesture) -> None:
        logger.debug("play: %s", gesture.note.span_id)

    def stop(self) -> None:
        logger.info("stopping audio server")
        for _, nodes in self._playing.values():
            self._release(nodes)
        time.sleep(_RELEASE_HOLD_S)
        self._playing.clear()
        self._released.clear()
        self._server.stop()
