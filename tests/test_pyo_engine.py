"""PyoEngine logic, verified against a fake pyo module (no audio hardware needed)."""
import sys
import types

import pytest

from accobs.sound.engine import PyoEngine, _select_output_device
from accobs.sound.mapping import Instrument, Note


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
        self.output_device = None
        self.calls: list[str] = []

    def setOutputDevice(self, index):
        self.output_device = index
        self.calls.append("setOutputDevice")

    def boot(self):
        self.calls.append("boot")
        return self

    def start(self):
        pass

    def stop(self):
        self.stopped = True


def _fake_pa_get_output_devices():
    return [], []


@pytest.fixture
def fake_pyo(monkeypatch):
    module = types.ModuleType("pyo")
    module.LFO = FakeLFO
    module.Server = FakeServer
    module.SigTo = FakeSigTo
    module.pa_get_output_devices = _fake_pa_get_output_devices
    monkeypatch.setitem(sys.modules, "pyo", module)
    return module


def test_release_holds_nodes_through_ramp(fake_pyo):
    engine = PyoEngine()
    engine.update(frozenset({Note(span_id="a", freq=220.0, instrument=Instrument.PLUCK,
                                  length_s=0.1, pan=0.0, error=False)}))
    _, nodes = engine._playing["a"]

    engine.update(frozenset())  # release span "a"

    assert "a" not in engine._playing
    assert nodes[0].mul.value == 0  # ramped to 0, not left playing
    assert any(held is nodes for _, held in engine._released)  # not GC'd yet


def test_changed_voice_restarts_with_new_params(fake_pyo):
    engine = PyoEngine()
    v1 = Note(span_id="a", freq=220.0, instrument=Instrument.PLUCK,
              length_s=0.1, pan=0.0, error=False)
    engine.update(frozenset({v1}))
    _, old_nodes = engine._playing["a"]

    v2 = Note(span_id="a", freq=330.0, instrument=Instrument.PLUCK,
              length_s=0.1, pan=0.0, error=False)  # same span_id, different freq
    engine.update(frozenset({v2}))
    new_voice, new_nodes = engine._playing["a"]

    assert new_voice == v2
    assert new_nodes[0].freq == 330.0
    assert old_nodes[0].mul.value == 0  # old voice released, not left playing
    assert any(held is old_nodes for _, held in engine._released)


def test_unchanged_voice_does_not_restart(fake_pyo):
    engine = PyoEngine()
    v = Note(span_id="a", freq=220.0, instrument=Instrument.PLUCK,
             length_s=0.1, pan=0.0, error=False)
    engine.update(frozenset({v}))
    _, nodes_before = engine._playing["a"]

    engine.update(frozenset({v}))  # identical voice again
    _, nodes_after = engine._playing["a"]

    assert nodes_after is nodes_before  # same oscillators, not restarted


def test_stop_ramps_down_playing_voices_then_stops_server(fake_pyo):
    engine = PyoEngine()
    engine.update(frozenset({Note(span_id="a", freq=220.0, instrument=Instrument.PLUCK,
                                  length_s=0.1, pan=0.0, error=False)}))
    _, nodes = engine._playing["a"]

    engine.stop()

    assert nodes[0].mul.value == 0     # ramped to 0, not cut abruptly
    assert engine._server.stopped is True


# -- _select_output_device: pure function, no fake pyo needed --

_DEVICE_NAMES = ["HDA Intel PCH: ALC1220 Analog (hw:0,0)", "pulse", "pipewire", "default"]
_DEVICE_INDEXES = [0, 1, 2, 18]


def test_select_prefers_pipewire_over_pulse_and_others():
    assert _select_output_device(None, _DEVICE_NAMES, _DEVICE_INDEXES) == 2


def test_select_returns_none_when_no_bridge_device_present():
    names = ["HDA Intel PCH: ALC1220 Analog (hw:0,0)", "default"]
    indexes = [0, 18]

    assert _select_output_device(None, names, indexes) is None


def test_select_env_digit_returns_that_index():
    assert _select_output_device("0", _DEVICE_NAMES, _DEVICE_INDEXES) == 0


def test_select_env_name_substring_resolves_case_insensitively():
    assert _select_output_device("PULSE", _DEVICE_NAMES, _DEVICE_INDEXES) == 1


def test_select_env_matching_nothing_raises():
    with pytest.raises(ValueError):
        _select_output_device("nonexistent", _DEVICE_NAMES, _DEVICE_INDEXES)


def test_engine_sets_output_device_before_boot_when_pipewire_present(monkeypatch, fake_pyo):
    monkeypatch.delenv("ACCOBS_AUDIO_DEVICE", raising=False)
    fake_pyo.pa_get_output_devices = lambda: (_DEVICE_NAMES, _DEVICE_INDEXES)

    engine = PyoEngine()

    assert engine._server.output_device == 2
    assert engine._server.calls == ["setOutputDevice", "boot"]
