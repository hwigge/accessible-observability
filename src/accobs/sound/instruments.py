"""pyo voice construction. Receives the pyo module — never imports it."""
from accobs.sound.mapping import Instrument, Note

_MINOR_SECOND = 2 ** (1 / 12)
_ERROR_AMP = 0.7
# The pluck's noise burst is driven at a fixed level; only the body envelope
# carries `amp`, so pluck output is linear in `amp` like the other instruments.
_EXCITER_LEVEL = 1.0

# Adsr release times, in seconds. `Adsr.stop()` *starts* this release rather
# than cutting the voice, so a caller that drops its reference before the tail
# has run produces an audible click. `InstrumentVoice.release_s` publishes the
# longest tail in the voice so the engine can hold on to it long enough.
_PLUCK_RELEASE_S = 0.3
_PAD_RELEASE_S = 0.25
_BELL_RELEASE_S = 0.5
_TRANSIENT_RELEASE_S = 0.01


class InstrumentVoice:
    def __init__(self, nodes: tuple[object, ...],
                 envelopes: tuple[object, ...], release_s: float) -> None:
        self.nodes = nodes
        self.release_s = release_s
        self._envelopes = envelopes
        self._released = False

    def release(self) -> bool:
        """Start the release once; report whether it started now."""
        if self._released:
            return False
        self._released = True
        for env in self._envelopes:
            env.stop()
        return True


def _one_layer(pyo, kind: Instrument, freq: float, length_s: float,
               sustained: bool, amp: float,
               pan01: float, gain: float) -> tuple[list[object], list[object], float]:
    dur = 0 if sustained else length_s
    if kind is Instrument.PLUCK:
        exciter_env = pyo.Adsr(0.001, 0.02, 0.0, _TRANSIENT_RELEASE_S,
                               dur=0.03, mul=_EXCITER_LEVEL).play()
        noise = pyo.Noise(mul=exciter_env)
        amp_env = pyo.Adsr(0.002, 0.05, 0.6, _PLUCK_RELEASE_S, dur=dur,
                           mul=amp).play()
        body = pyo.Waveguide(noise, freq=freq, dur=length_s * 2, mul=amp_env)
        nodes: list[object] = [exciter_env, noise, amp_env, body]
        envelopes: list[object] = [exciter_env, amp_env]
        release_s = _PLUCK_RELEASE_S
    elif kind is Instrument.PAD:
        amp_env = pyo.Adsr(0.06, 0.1, 0.7, _PAD_RELEASE_S, dur=dur,
                           mul=amp).play()
        osc = pyo.RCOsc(freq=freq, sharp=0.25, mul=amp_env)
        body = pyo.MoogLP(osc, freq=freq * 3, res=0.2)
        nodes = [amp_env, osc, body]
        envelopes = [amp_env]
        release_s = _PAD_RELEASE_S
    else:  # BELL
        amp_env = pyo.Adsr(0.002, 0.3, 0.2, _BELL_RELEASE_S, dur=dur,
                           mul=amp).play()
        body = pyo.FM(carrier=freq, ratio=1.4, index=6, mul=amp_env)
        nodes = [amp_env, body]
        envelopes = [amp_env]
        release_s = _BELL_RELEASE_S
    panner = pyo.Pan(body, outs=2, pan=pan01)
    verb = pyo.Freeverb(panner, size=0.8, damp=0.6, bal=0.15, mul=gain).out()
    nodes.append(panner)
    nodes.append(verb)
    return nodes, envelopes, release_s


def build_voice(pyo, note: Note, sustained: bool, amp: float,
                gain: float = 1.0) -> InstrumentVoice:
    pan01 = (note.pan + 1) / 2
    nodes, envelopes, release_s = _one_layer(
        pyo, note.instrument, note.freq, note.length_s, sustained, amp, pan01, gain)
    if note.error:
        n2, e2, r2 = _one_layer(pyo, note.instrument, note.freq * _MINOR_SECOND,
                                note.length_s, sustained, amp * _ERROR_AMP,
                                pan01, gain)
        burst_env = pyo.Adsr(0.001, 0.05, 0.0, _TRANSIENT_RELEASE_S, dur=0.06,
                             mul=amp).play()
        burst_noise = pyo.Noise(mul=burst_env)
        burst = pyo.ButBP(burst_noise, freq=note.freq * 2, q=5)
        burst_pan = pyo.Pan(burst, outs=2, pan=pan01)
        burst_verb = pyo.Freeverb(
            burst_pan, size=0.8, damp=0.6, bal=0.15, mul=gain).out()
        nodes = list(nodes) + list(n2) + [burst_env, burst_noise, burst, burst_pan,
                                          burst_verb]
        envelopes = list(envelopes) + list(e2) + [burst_env]
        release_s = max(release_s, r2, _TRANSIENT_RELEASE_S)
    return InstrumentVoice(nodes=tuple(nodes), envelopes=tuple(envelopes),
                           release_s=release_s)
