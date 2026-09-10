"""Active trace and reusable audio session."""
from accobs.scrub.controller import Controller
from accobs.scrub.navigator import Navigator
from accobs.settings import SoundSettings
from accobs.sound.engine import Engine
from accobs.sound.mapping import Gesture, note_for_span
from accobs.trace.model import Trace


class Session:
    """Own the active trace while reusing one audio engine.

    Before the first replacement, trace, name, controller, navigator and
    example_id are ``None``; preview is a no-op and silence still clears audio.
    """

    def __init__(self, engine: Engine, settings: SoundSettings) -> None:
        self.engine = engine
        self.settings = settings
        self.trace: Trace | None = None
        self.name: str | None = None
        self.controller: Controller | None = None
        self.navigator: Navigator | None = None
        self.example_id: str | None = None
        self._closed = False
        self.engine.configure(settings)

    def replace(self, trace: Trace, name: str, *,
                example_id: str | None = None) -> None:
        """Replace the active trace after constructing its navigation state."""
        try:
            controller = Controller(trace, self.engine, self.settings)
            navigator = Navigator(trace)
            # Position the scrub cursor silently at the initial focus. Calling
            # Controller.seek here would emit a scrub update before the swap.
            controller.cursor.seek(navigator.focus.start_ns)
        except IndexError as exc:
            raise ValueError("trace has no root span") from exc

        self.engine.clear()
        self.trace = trace
        self.name = name
        self.controller = controller
        self.navigator = navigator
        self.example_id = example_id

    def apply_settings(self, settings: SoundSettings) -> None:
        self.engine.configure(settings)
        self.settings = settings
        if self.controller is not None:
            self.controller.set_settings(settings)

    def preview(self) -> None:
        if self.trace is None or self.navigator is None:
            return
        self.engine.clear()
        self.engine.play(Gesture(
            note_for_span(self.navigator.focus, self.trace, self.settings),
            frozenset(),
        ))

    def silence(self) -> None:
        self.engine.clear()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.engine.stop()
