"""PyoEngine logic, verified against a fake pyo module (no audio hardware needed)."""
import sys
import types

import pytest

from accobs.sound.engine import PyoEngine
from accobs.sound.mapping import Voice


class FakeSigTo:
    def __init__(self, value, time):
        self.value = value
        self.time = time


class FakeLFO:
    def __init__(self, freq, type, sharp, mul):
        self.freq = freq
        self.type = type
        self.sharp = sharp
        self.mul = mul

    def out(self):
        return self


class FakeServer:
    def __init__(self, duplex=0):
        self.duplex = duplex
        self.stopped = False

    def boot(self):
        return self

    def start(self):
        pass

    def stop(self):
        self.stopped = True


@pytest.fixture
def fake_pyo(monkeypatch):
    module = types.ModuleType("pyo")
    module.LFO = FakeLFO
    module.Server = FakeServer
    module.SigTo = FakeSigTo
    monkeypatch.setitem(sys.modules, "pyo", module)
    return module


def test_release_holds_nodes_through_ramp(fake_pyo):
    engine = PyoEngine()
    engine.update(frozenset({Voice("a", 220.0, 0, False)}))
    _, nodes = engine._playing["a"]

    engine.update(frozenset())  # release span "a"

    assert "a" not in engine._playing
    assert nodes[0].mul.value == 0  # ramped to 0, not left playing
    assert any(held is nodes for _, held in engine._released)  # not GC'd yet


def test_changed_voice_restarts_with_new_params(fake_pyo):
    engine = PyoEngine()
    v1 = Voice("a", 220.0, 0, False)
    engine.update(frozenset({v1}))
    _, old_nodes = engine._playing["a"]

    v2 = Voice("a", 330.0, 0, False)  # same span_id, different freq
    engine.update(frozenset({v2}))
    new_voice, new_nodes = engine._playing["a"]

    assert new_voice == v2
    assert new_nodes[0].freq == 330.0
    assert old_nodes[0].mul.value == 0  # old voice released, not left playing
    assert any(held is old_nodes for _, held in engine._released)


def test_unchanged_voice_does_not_restart(fake_pyo):
    engine = PyoEngine()
    v = Voice("a", 220.0, 0, False)
    engine.update(frozenset({v}))
    _, nodes_before = engine._playing["a"]

    engine.update(frozenset({v}))  # identical voice again
    _, nodes_after = engine._playing["a"]

    assert nodes_after is nodes_before  # same oscillators, not restarted


def test_stop_ramps_down_playing_voices_then_stops_server(fake_pyo):
    engine = PyoEngine()
    engine.update(frozenset({Voice("a", 220.0, 0, False)}))
    _, nodes = engine._playing["a"]

    engine.stop()

    assert nodes[0].mul.value == 0     # ramped to 0, not cut abruptly
    assert engine._server.stopped is True
