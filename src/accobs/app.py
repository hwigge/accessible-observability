"""Desktop startup and ownership of the audio session lifecycle."""
import logging
import os

from PySide6.QtWidgets import QApplication

from accobs.session import Session
from accobs.settings import SoundSettings
from accobs.sound.engine import PyoEngine, SilentEngine
from accobs.trace.model import Trace
from accobs.ui.window import MainWindow

logger = logging.getLogger(__name__)


def _silent_status(reason: str | None = None, *, requested: str | None = None) -> str:
    selection = requested or os.environ.get("ACCOBS_AUDIO_DEVICE") or "automatic"
    if reason:
        return f"Audio: silent — audio startup failed: {reason}; output: {selection}"
    return f"Audio: silent (requested); output: {selection}"


def _active_status(engine: PyoEngine, requested: str | None) -> str:
    selection = getattr(engine, "output_device", None) or requested or "automatic"
    return f"Audio: active; output: {selection}"


def run_client(trace: Trace, name: str, settings: SoundSettings, *,
               silent: bool, audio_device: str | None,
               example_id: str | None = None) -> int:
    """Create one GUI/session pair, run it, and always release its engine."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    engine = None
    audio_status: str
    if silent:
        engine = SilentEngine(settings)
        audio_status = _silent_status(requested=audio_device)
    else:
        try:
            engine = PyoEngine(settings, audio_device=audio_device)
        except Exception as exc:
            # Audio initialization is the sole boundary where startup failures
            # are translated into a usable silent client.
            logger.warning("audio startup failed; continuing silently: %s", exc)
            engine = SilentEngine(settings)
            audio_status = _silent_status(str(exc), requested=audio_device)
        else:
            audio_status = _active_status(engine, audio_device)

    session = None
    try:
        session = Session(engine, settings)
        session.replace(trace, name, example_id=example_id)
        window = MainWindow(session, audio_status)
        window.show()
        return app.exec()
    finally:
        if session is not None:
            session.close()
        elif engine is not None:
            engine.stop()
