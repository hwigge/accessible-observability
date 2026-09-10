from types import SimpleNamespace

import pytest

from accobs.settings import SoundSettings
from accobs.trace.model import Span, Trace


def make_trace():
    return Trace(spans=(Span(
        span_id="root", parent_id=None, name="root", service="svc",
        start_ns=1, end_ns=2, error=False, depth=0),))


class FakeEngine:
    def __init__(self):
        self.stopped = 0
        self.configured = []

    def configure(self, settings):
        self.configured.append(settings)

    def stop(self):
        self.stopped += 1


class FakeSession:
    def __init__(self, engine, settings):
        self.engine = engine
        self.settings = settings
        self.controller = SimpleNamespace()
        self.trace = None
        self.navigator = None
        self.replaced = []
        self.closed = 0

    def replace(self, trace, name, *, example_id=None):
        self.trace = trace
        self.replaced.append((trace, name, example_id))

    def close(self):
        self.closed += 1
        self.engine.stop()


class FakeApp:
    def __init__(self):
        self.exec_calls = 0

    def exec(self):
        self.exec_calls += 1
        return 23


def install_fakes(monkeypatch, *, engine=None, session_cls=FakeSession,
                  window_cls=None, app=None):
    import accobs.app as target

    engine = engine or FakeEngine()
    app = app or FakeApp()
    window_cls = window_cls or type("Window", (), {
        "__init__": lambda self, session, status: setattr(self, "args", (session, status)),
        "show": lambda self: None,
    })
    monkeypatch.setattr(target, "QApplication", type("QApplication", (), {
        "instance": staticmethod(lambda: app),
    }))
    monkeypatch.setattr(target, "SilentEngine", lambda settings: engine)
    monkeypatch.setattr(target, "Session", session_cls)
    monkeypatch.setattr(target, "MainWindow", window_cls)
    return target, engine, app


def test_run_client_uses_silent_engine_and_returns_event_loop_code(monkeypatch):
    target, engine, app = install_fakes(monkeypatch)

    assert target.run_client(make_trace(), "Checkout", SoundSettings(),
                             silent=True, audio_device=None) == 23
    assert engine.configured == []  # Session is responsible for configure.
    assert engine.stopped == 1
    assert app.exec_calls == 1


def test_run_client_does_not_construct_real_audio_in_silent_mode(monkeypatch):
    target, _, _ = install_fakes(monkeypatch)
    pyo_called = False

    def fail_pyo(*args, **kwargs):
        nonlocal pyo_called
        pyo_called = True
        raise AssertionError("PyoEngine constructed")

    monkeypatch.setattr(target, "PyoEngine", fail_pyo)
    target.run_client(make_trace(), "Checkout", SoundSettings(),
                      silent=True, audio_device="pipewire")
    assert pyo_called is False


def test_run_client_falls_back_to_silent_after_audio_start_failure(monkeypatch, caplog):
    target, fallback, _ = install_fakes(monkeypatch)

    class BrokenAudio:
        def __init__(self, settings, audio_device=None):
            raise RuntimeError("device unavailable")

    monkeypatch.setattr(target, "PyoEngine", BrokenAudio)
    target.run_client(make_trace(), "Checkout", SoundSettings(),
                      silent=False, audio_device="bad")

    assert fallback.stopped == 1
    assert "device unavailable" in caplog.text


def test_run_client_cleans_up_engine_if_session_construction_fails(monkeypatch):
    target, engine, app = install_fakes(monkeypatch)

    class BrokenSession:
        def __init__(self, engine, settings):
            raise RuntimeError("session setup failed")

    monkeypatch.setattr(target, "Session", BrokenSession)

    with pytest.raises(RuntimeError, match="session setup failed"):
        target.run_client(make_trace(), "Checkout", SoundSettings(),
                          silent=True, audio_device=None)
    assert engine.stopped == 1
    assert app.exec_calls == 0


def test_run_client_cleans_up_after_window_failure(monkeypatch):
    class BrokenWindow:
        def __init__(self, session, status):
            raise RuntimeError("window setup failed")

    target, engine, app = install_fakes(monkeypatch, window_cls=BrokenWindow)

    with pytest.raises(RuntimeError, match="window setup failed"):
        target.run_client(make_trace(), "Checkout", SoundSettings(),
                          silent=True, audio_device=None)
    assert engine.stopped == 1
    assert app.exec_calls == 0


def test_run_client_cleans_up_after_event_loop_failure(monkeypatch):
    target, engine, app = install_fakes(monkeypatch)
    app.exec = lambda: (_ for _ in ()).throw(RuntimeError("event loop failed"))

    with pytest.raises(RuntimeError, match="event loop failed"):
        target.run_client(make_trace(), "Checkout", SoundSettings(),
                          silent=True, audio_device=None)
    assert engine.stopped == 1
