"""pyo voice construction. Receives the pyo module — never imports it."""
from accobs.sound.mapping import Instrument, Note

_MINOR_SECOND = 2 ** (1 / 12)
_ERROR_AMP = 0.7


class InstrumentVoice:
    def __init__(self, nodes: tuple[object, ...],
                 envelopes: tuple[object, ...]) -> None:
        self.nodes = nodes
        self._envelopes = envelopes
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        for env in self._envelopes:
            env.stop()


def _one_layer(pyo, kind: Instrument, freq: float, length_s: float,
               sustained: bool, amp: float, pan01: float):
    dur = 0 if sustained else length_s
    if kind is Instrument.PLUCK:
        exciter_env = pyo.Adsr(0.001, 0.02, 0.0, 0.01, dur=0.03, mul=amp).play()
        noise = pyo.Noise(mul=exciter_env)
        amp_env = pyo.Adsr(0.002, 0.05, 0.6, 0.3, dur=dur, mul=amp).play()
        body = pyo.Waveguide(noise, freq=freq, dur=length_s * 2, mul=amp_env)
        nodes: list[object] = [exciter_env, noise, amp_env, body]
        envelopes: list[object] = [exciter_env, amp_env]
    elif kind is Instrument.PAD:
        amp_env = pyo.Adsr(0.06, 0.1, 0.7, 0.25, dur=dur, mul=amp).play()
        osc = pyo.RCOsc(freq=freq, sharp=0.25, mul=amp_env)
        body = pyo.MoogLP(osc, freq=freq * 3, res=0.2)
        nodes = [amp_env, osc, body]
        envelopes = [amp_env]
    else:  # BELL
        amp_env = pyo.Adsr(0.002, 0.3, 0.2, 0.5, dur=dur, mul=amp).play()
        body = pyo.FM(carrier=freq, ratio=1.4, index=6, mul=amp_env)
        nodes = [amp_env, body]
        envelopes = [amp_env]
    panner = pyo.Pan(body, outs=2, pan=pan01)
    verb = pyo.Freeverb(panner, size=0.8, damp=0.6, bal=0.15).out()
    nodes.append(panner)
    nodes.append(verb)
    return nodes, envelopes


def build_voice(pyo, note: Note, sustained: bool, amp: float) -> InstrumentVoice:
    pan01 = (note.pan + 1) / 2
    nodes, envelopes = _one_layer(pyo, note.instrument, note.freq,
                                  note.length_s, sustained, amp, pan01)
    if note.error:
        n2, e2 = _one_layer(pyo, note.instrument, note.freq * _MINOR_SECOND,
                            note.length_s, sustained, amp * _ERROR_AMP, pan01)
        burst_env = pyo.Adsr(0.001, 0.05, 0.0, 0.01, dur=0.06, mul=amp).play()
        burst_noise = pyo.Noise(mul=burst_env)
        burst = pyo.ButBP(burst_noise, freq=note.freq * 2, q=5)
        burst_pan = pyo.Pan(burst, outs=2, pan=pan01)
        burst_verb = pyo.Freeverb(burst_pan, size=0.8, damp=0.6, bal=0.15).out()
        nodes = list(nodes) + list(n2) + [burst_env, burst_noise, burst, burst_pan,
                                          burst_verb]
        envelopes = list(envelopes) + list(e2) + [burst_env]
    return InstrumentVoice(nodes=tuple(nodes), envelopes=tuple(envelopes))
