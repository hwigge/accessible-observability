"""Engine seam: the only boundary the audio hardware sits behind."""
import logging
import os
import time
from typing import Protocol

from accobs.sound.instruments import InstrumentVoice, build_voice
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
_RELEASE_HOLD_S = 0.1
CONTEXT_AMP = 0.25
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
        from pyo import Server, pa_get_output_devices
        import pyo as pyo_mod

        self._pyo = pyo_mod
        self._server = Server(duplex=0)
        names, indexes = pa_get_output_devices()
        index = _select_output_device(os.environ.get("ACCOBS_AUDIO_DEVICE"), names, indexes)
        if index is not None:
            logger.info("selecting audio output device: %s", names[indexes.index(index)])
            self._server.setOutputDevice(index)
        self._server.boot()
        self._server.start()
        self._playing: dict[str, tuple[Note, InstrumentVoice]] = {}
        self._context: dict[str, tuple[Note, InstrumentVoice]] = {}
        self._released: list[tuple[float, InstrumentVoice]] = []
        # Reverb bus: ~15% wet, fed from the server's own output.
        self._verb = pyo_mod.Freeverb(pyo_mod.Input(chnl=[0, 1]), size=0.8,
                                       damp=0.6, bal=1.0, mul=0.15).out()

    def update(self, notes: frozenset[Note]) -> None:
        self._purge_released()
        wanted = {n.span_id: n for n in notes}
        for span_id, (note, voice) in list(self._playing.items()):
            if span_id not in wanted or wanted[span_id] != note:
                del self._playing[span_id]
                self._release_voice(voice, hold_s=_RELEASE_HOLD_S)
        for span_id, note in wanted.items():
            if span_id not in self._playing:
                voice = build_voice(self._pyo, note, sustained=True,
                                    amp=_VOICE_AMP)
                self._playing[span_id] = (note, voice)

    def play(self, gesture: Gesture) -> None:
        self._purge_released()
        for _, voice in self._context.values():
            self._release_voice(voice, hold_s=_RELEASE_HOLD_S)
        self._context.clear()
        focus_voice = build_voice(self._pyo, gesture.note, sustained=False,
                                  amp=_VOICE_AMP)
        self._release_voice(focus_voice, hold_s=gesture.note.length_s + 1.0,
                            already_released=True)
        for note in gesture.context:
            voice = build_voice(self._pyo, note, sustained=True,
                                amp=_VOICE_AMP * CONTEXT_AMP)
            self._context[note.span_id] = (note, voice)

    def _release_voice(self, voice: InstrumentVoice, hold_s: float,
                       already_released: bool = False) -> None:
        if not already_released:
            voice.release()
        self._released.append((time.monotonic() + hold_s, voice))

    def _purge_released(self) -> None:
        now = time.monotonic()
        self._released = [(t, v) for t, v in self._released if t > now]

    def stop(self) -> None:
        logger.info("stopping audio server")
        for _, voice in self._playing.values():
            voice.release()
        for _, voice in self._context.values():
            voice.release()
        time.sleep(_RELEASE_HOLD_S)
        self._playing.clear()
        self._context.clear()
        self._released.clear()
        self._server.stop()
