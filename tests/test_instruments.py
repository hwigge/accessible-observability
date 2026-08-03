"""Unit tests for instrument voice construction against a recording fake pyo."""
from accobs.sound.instruments import build_voice
from accobs.sound.mapping import Instrument, Note


class FakeNode:
    def __init__(self, kind, **kwargs):
        self.kind = kind
        self.kwargs = kwargs
        self.played = False
        self.stopped = False
        self.outed = False

    def play(self):
        self.played = True
        return self

    def stop(self):
        self.stopped = True
        return self

    def out(self):
        self.outed = True
        return self


class FakePyo:
    def __init__(self):
        self.created: list[FakeNode] = []

    def __getattr__(self, kind):
        def factory(*args, **kwargs):
            node = FakeNode(kind, args=args, **kwargs)
            self.created.append(node)
            return node
        return factory


def note(instrument, error=False, pan=0.0):
    return Note(span_id="s", freq=220.0, instrument=instrument,
                length_s=0.5, pan=pan, error=error)


def test_pluck_builds_waveguide_and_plays_envelopes():
    pyo = FakePyo()
    voice = build_voice(pyo, note(Instrument.PLUCK), sustained=False, amp=0.15)
    kinds = [n.kind for n in pyo.created]
    assert "Waveguide" in kinds and "Noise" in kinds and "Pan" in kinds
    assert any(n.kind == "Adsr" and n.played for n in pyo.created)
    assert any(n.kind == "Pan" and n.outed for n in pyo.created)
    assert voice.nodes


def test_pad_and_bell_recipes():
    for instrument, expected in ((Instrument.PAD, "MoogLP"),
                                 (Instrument.BELL, "FM")):
        pyo = FakePyo()
        build_voice(pyo, note(instrument), sustained=False, amp=0.15)
        assert expected in [n.kind for n in pyo.created]


def test_error_adds_detuned_copy_and_burst():
    pyo = FakePyo()
    build_voice(pyo, note(Instrument.BELL, error=True), sustained=False, amp=0.15)
    fms = [n for n in pyo.created if n.kind == "FM"]
    assert len(fms) == 2
    carriers = sorted(n.kwargs["carrier"] for n in fms)
    assert abs(carriers[1] / carriers[0] - 2 ** (1 / 12)) < 1e-9
    assert "ButBP" in [n.kind for n in pyo.created]


def test_pan_mapping_and_sustained_release():
    pyo = FakePyo()
    voice = build_voice(pyo, note(Instrument.PAD, pan=0.8), sustained=True,
                        amp=0.15)
    pans = [n for n in pyo.created if n.kind == "Pan"]
    assert all(abs(n.kwargs["pan"] - 0.9) < 1e-9 for n in pans)
    voice.release()
    assert any(n.kind == "Adsr" and n.stopped for n in pyo.created)
    voice.release()                       # idempotent, no exception
