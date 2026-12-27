"""Real pyo audio rendered offline to WAV, then measured. No audio hardware.

The fake pyo checks gain routing; only a real render shows what the
instruments actually sound like. The server is seeded so the noise that
excites a pluck is the same on every run, which makes its peak repeatable.
"""
import array
import math
import wave

import pytest

pyo = pytest.importorskip("pyo")

from accobs.settings import SoundSettings
from accobs.sound.engine import _VOICE_AMP
from accobs.sound.instruments import build_voice
from accobs.sound.mapping import (MAX_CONTEXT_VOICES, Instrument, Note,
                                  context_gain)

_SEED = 1
_DOUBLING_DB = 20 * math.log10(2)


def _render_peak(path, voices, dur_s=1.0):
    """Render (note, sustained, amp, gain) voices; return the peak sample, 0..1."""
    server = pyo.Server(audio="offline", nchnls=2, duplex=0)
    server.setGlobalSeed(_SEED)
    server.boot()
    try:
        server.recordOptions(dur=dur_s, filename=str(path), fileformat=0,
                             sampletype=0)                 # WAV, 16-bit
        live = [build_voice(pyo, note, sustained, amp=amp, gain=gain)
                for note, sustained, amp, gain in voices]  # held until rendered
        server.start()                                     # offline: blocks
    finally:
        server.shutdown()
    del live
    with wave.open(str(path)) as wav:
        samples = array.array("h", wav.readframes(wav.getnframes()))
    return max(map(abs, samples)) / 32768


def _one_shot_peak(tmp_path, instrument, amp):
    note = Note("n", 220.0, instrument, 0.5, 0.0, False)
    return _render_peak(tmp_path / f"{instrument.name}-{amp}.wav",
                        [(note, False, amp, 1.0)])


def _db(ratio):
    return 20 * math.log10(ratio)


def test_one_shot_instruments_peak_within_6_db_of_each_other(tmp_path):
    peaks = {i.name: _one_shot_peak(tmp_path, i, _VOICE_AMP) for i in Instrument}
    assert _db(max(peaks.values()) / min(peaks.values())) < 6.0, peaks


def test_pluck_peak_rises_6_db_when_amp_doubles(tmp_path):
    single = _one_shot_peak(tmp_path, Instrument.PLUCK, _VOICE_AMP)
    double = _one_shot_peak(tmp_path, Instrument.PLUCK, 2 * _VOICE_AMP)
    # Same seed, same excitation: the chain is linear, so only 16-bit
    # quantisation separates the result from 6.02 dB.
    assert _db(double / single) == pytest.approx(_DOUBLING_DB, abs=0.5)


def _full_chord_peak(path, settings, note):
    """Focus one-shot plus a full chord of identical, phase-aligned copies,
    at the gains PyoEngine.play uses."""
    chord_gain = context_gain(settings, MAX_CONTEXT_VOICES)
    return _render_peak(path, [(note, False, _VOICE_AMP, settings.volume)]
                        + [(note, True, _VOICE_AMP, chord_gain)]
                        * MAX_CONTEXT_VOICES)


def test_full_non_error_context_chord_peaks_below_0_9(tmp_path):
    """Worst non-error case: identical PAD voices at full volume and context
    level, panned hard so one channel carries it all."""
    pad = Note("pad", 220.0, Instrument.PAD, 0.5, 1.0, False)
    peak = _full_chord_peak(tmp_path / "chord.wav",
                            SoundSettings(volume=1.0, context_level=1.0), pad)
    # PAD has no noise, so the peak is fixed (0.62). The floor proves the
    # sustained chord sounded: the focus one-shot alone peaks near 0.16.
    # Error-flagged PADs at these settings exceed full scale (about 1.00 at
    # pan 0.8, 1.02 hard-panned); the next test covers them at defaults.
    assert 0.5 < peak < 0.9


def test_error_context_chord_at_default_settings_peaks_below_0_5(tmp_path):
    """Error-flagged PADs add a detuned layer and a noise burst. At default
    volume (1.0) and context level (0.25), at the widest default pan, a full
    chord of them stays below 0.5."""
    settings = SoundSettings()
    pad = Note("pad", 220.0, Instrument.PAD, 0.5, settings.pan_range, True)
    peak = _full_chord_peak(tmp_path / "error-chord.wav", settings, pad)
    # Measured 0.4475; seeds 1-20 span 0.4470-0.4479, so the burst barely
    # moves the peak. The floor sits above the focus note alone (0.26).
    assert 0.35 < peak < 0.5
