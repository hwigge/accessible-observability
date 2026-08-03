"""Engine seam: the only boundary the audio hardware sits behind."""
import logging
import os
import time
from typing import Protocol

from accobs.sound.instruments import InstrumentVoice, build_voice
from accobs.sound.mapping import (BASE_FREQ, MIN_NOTE_S, Gesture, Instrument,
                                  Note)

logger = logging.getLogger(__name__)


class Engine(Protocol):
    def update(self, voices: frozenset[Note]) -> None: ...
    def play(self, gesture: Gesture) -> None: ...
    def bump(self) -> None: ...
    def stop(self) -> None: ...


class SilentEngine:
    """Records updates instead of playing them. For tests and --silent."""

    def __init__(self) -> None:
        self.updates: list[frozenset[Note]] = []
        self.gestures: list[Gesture] = []
        self.bumps = 0
        self.stopped = False

    def update(self, voices: frozenset[Note]) -> None:
        self.updates.append(voices)

    def play(self, gesture: Gesture) -> None:
        self.gestures.append(gesture)

    def bump(self) -> None:
        self.bumps += 1

    def stop(self) -> None:
        self.stopped = True


_VOICE_AMP = 0.15
# GC safety margin added on top of a voice's own Adsr release time. The voice
# must outlive its release tail: dropping the last reference frees the pyo
# streams instantly, which cuts the tail mid-envelope and clicks.
_RELEASE_HOLD_S = 0.1
CONTEXT_AMP = 0.25
_BUMP_AMP = 0.5
_BUMP_SPAN_ID = "__bump__"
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

    def update(self, notes: frozenset[Note]) -> None:
        """Scrub mode: sustain exactly the notes under the cursor.

        Entering Scrub mode also ends the Navigate-mode context chord — the
        design spec has the chord sustain only "until the next play/update
        call". Without this the chord drones under the whole scrub session.
        """
        self._purge_released()
        self._release_pool(self._context)
        wanted = {n.span_id: n for n in notes}
        for span_id, (note, voice) in list(self._playing.items()):
            if span_id not in wanted or wanted[span_id] != note:
                del self._playing[span_id]
                self._release_voice(voice)
        for span_id, note in wanted.items():
            if span_id not in self._playing:
                voice = build_voice(self._pyo, note, sustained=True,
                                    amp=_VOICE_AMP)
                self._playing[span_id] = (note, voice)

    def play(self, gesture: Gesture) -> None:
        """Navigate mode: one-shot focused note plus a quiet context chord.

        Releases the Scrub-mode sustains as well as the previous chord, so a
        mode switch never leaves a full-amplitude voice hanging.
        """
        self._purge_released()
        self._release_pool(self._playing)
        self._release_pool(self._context)
        focus_voice = build_voice(self._pyo, gesture.note, sustained=False,
                                  amp=_VOICE_AMP)
        self._release_voice(focus_voice, extra_s=gesture.note.length_s + 1.0,
                            already_released=True)
        for note in gesture.context:
            voice = build_voice(self._pyo, note, sustained=True,
                                amp=_VOICE_AMP * CONTEXT_AMP)
            self._context[note.span_id] = (note, voice)

    def bump(self) -> None:
        """A refused move: a short, quiet tick. Leaves both pools untouched."""
        self._purge_released()
        note = Note(span_id=_BUMP_SPAN_ID, freq=BASE_FREQ / 2,
                    instrument=Instrument.PLUCK, length_s=MIN_NOTE_S,
                    pan=0.0, error=False)
        voice = build_voice(self._pyo, note, sustained=False,
                            amp=_VOICE_AMP * _BUMP_AMP)
        self._release_voice(voice, extra_s=note.length_s,
                            already_released=True)

    def _release_pool(self,
                      pool: dict[str, tuple[Note, InstrumentVoice]]) -> None:
        for _, voice in pool.values():
            self._release_voice(voice)
        pool.clear()

    def _release_voice(self, voice: InstrumentVoice, extra_s: float = 0.0,
                       already_released: bool = False) -> None:
        if not already_released:
            voice.release()
        hold_s = voice.release_s + _RELEASE_HOLD_S + extra_s
        self._released.append((time.monotonic() + hold_s, voice))

    def _purge_released(self) -> None:
        now = time.monotonic()
        self._released = [(t, v) for t, v in self._released if t > now]

    def stop(self) -> None:
        logger.info("stopping audio server")
        voices = [v for _, v in self._playing.values()]
        voices += [v for _, v in self._context.values()]
        for voice in voices:
            voice.release()
        tail_s = max((v.release_s for v in voices), default=0.0)
        time.sleep(tail_s + _RELEASE_HOLD_S)
        self._playing.clear()
        self._context.clear()
        self._released.clear()
        self._server.stop()
