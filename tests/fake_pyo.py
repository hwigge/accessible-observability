"""Shared fake `pyo` module for tests: records every node/server created via
factory-recording, so unit tests can assert on construction without audio hardware.
"""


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


class FakeServer:
    def __init__(self, duplex=0):
        self.duplex = duplex
        self.stopped = False
        self.booted = False
        self.started = False
        self.current_time_samples = 256
        self.stop_count = 0
        self.shutdown_count = 0
        self.output_device = None
        self.calls: list[str] = []

    def setOutputDevice(self, index):
        self.output_device = index
        self.calls.append("setOutputDevice")

    def boot(self):
        self.calls.append("boot")
        self.booted = True
        return self

    def start(self):
        self.started = True
        return self

    def getCurrentTimeInSamples(self):
        return self.current_time_samples

    def stop(self):
        self.stopped = True
        self.started = False
        self.stop_count += 1

    def shutdown(self):
        self.booted = False
        self.started = False
        self.shutdown_count += 1

    def getIsBooted(self):
        return int(self.booted)

    def getIsStarted(self):
        return int(self.started)


def _fake_pa_get_output_devices():
    return [], []


class FakePyo:
    """Records every node created through attribute-factory access
    (`pyo.Waveguide(...)`, `pyo.Adsr(...)`, etc.), and also provides
    `Server` and `pa_get_output_devices` so it can stand in for the whole
    `pyo` module in engine-level tests.
    """

    def __init__(self):
        self.created: list[FakeNode] = []
        self.Server = FakeServer
        self.pa_get_output_devices = _fake_pa_get_output_devices

    def __getattr__(self, kind):
        def factory(*args, **kwargs):
            node = FakeNode(kind, args=args, **kwargs)
            self.created.append(node)
            return node
        return factory


def signal_gain(node):
    """Evaluate multiplicative gain through the recorded signal graph.

    Oscillators supply a unit signal and DSP passes input amplitude through;
    this checks gain routing, not synthesis or perceived loudness.
    """
    if not isinstance(node, FakeNode):
        return node
    inputs = {"Waveguide", "MoogLP", "Pan", "Freeverb", "ButBP"}
    source = signal_gain(node.kwargs["args"][0]) if node.kind in inputs else 1.0
    return source * signal_gain(node.kwargs.get("mul", 1.0))
