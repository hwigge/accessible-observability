"""The single-window accessible-observability client."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QAccessible, QAccessibleEvent, QCloseEvent, QKeySequence
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMainWindow, QVBoxLayout, QWidget

from accobs.examples import EXAMPLES, load_example as load_bundled_example
from accobs.session import Session
from accobs.trace.otlp import load_trace
from accobs.ui.parameters import ParametersPanel
from accobs.ui.source_bar import SourceBar
from accobs.ui.trace_view import TraceView


class MainWindow(QMainWindow):
    """Compose source, trace and sound controls around one active session."""

    def __init__(self, session: Session, audio_status: str) -> None:
        super().__init__()
        if (session.trace is None or session.controller is None
                or session.navigator is None):
            raise ValueError("session has no active trace")
        self._session = session
        self._closed = False
        self._focus_region = 1
        self.setWindowTitle(f"accessible-observability — {session.name}")
        self.resize(1200, 760)

        self.source_bar = SourceBar(self)
        self.trace_view = TraceView(session, self)
        self.parameters = ParametersPanel(session.settings, self)

        self.audio_status = QLabel(audio_status, self)
        self.audio_status.setObjectName("audio_status")
        self.audio_status.setTextFormat(Qt.TextFormat.PlainText)
        self.audio_status.setAccessibleName(audio_status)
        self.audio_status.setWordWrap(True)

        self.window_status = QLabel("", self)
        self.window_status.setObjectName("window_status")
        self.window_status.setTextFormat(Qt.TextFormat.PlainText)
        self.window_status.setAccessibleName("")
        self.window_status.setWordWrap(True)

        self.keyboard_help = QLabel(
            "F6 / Shift+F6: switch areas · Ctrl+O: open trace · "
            "Waterfall Tab: next span · Escape: slider", self)
        self.keyboard_help.setObjectName("keyboard_help")
        self.keyboard_help.setTextFormat(Qt.TextFormat.PlainText)
        self.keyboard_help.setAccessibleName(self.keyboard_help.text())
        self.keyboard_help.setWordWrap(True)

        trace_and_parameters = QHBoxLayout()
        trace_and_parameters.addWidget(self.trace_view, stretch=1)
        trace_and_parameters.addWidget(self.parameters)
        trace_and_parameters.setStretch(0, 3)
        trace_and_parameters.setStretch(1, 1)

        layout = QVBoxLayout()
        layout.addWidget(self.audio_status)
        layout.addWidget(self.source_bar)
        layout.addLayout(trace_and_parameters, stretch=1)
        layout.addWidget(self.window_status)
        layout.addWidget(self.keyboard_help)
        central = QWidget(self)
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.source_bar.example_requested.connect(self.load_example)
        self.source_bar.open_requested.connect(self._choose_trace)
        self.parameters.settings_applied.connect(self._apply_settings)
        self.parameters.preview_requested.connect(self._preview_sound)
        self.parameters.silence_requested.connect(self._stop_sound)

        self._f6_forward = self._window_action("cycle_focus_forward", "F6",
                                               self._cycle_focus_forward)
        self._f6_backward = self._window_action(
            "cycle_focus_backward", "Shift+F6", self._cycle_focus_backward)
        self._open_action = self._window_action("open_trace_shortcut", "Ctrl+O",
                                                self._choose_trace)

        self._set_tab_order()
        self.source_bar.set_source(session.trace, session.name or "Trace",
                                   session.example_id)

    def _set_tab_order(self) -> None:
        # Replacement controls otherwise join the end of Qt's focus chain.
        QWidget.setTabOrder(self.source_bar.open_trace, self.trace_view.slider)
        QWidget.setTabOrder(self.trace_view.slider, self.parameters.base_frequency)
        QWidget.setTabOrder(self.parameters.stop_sound, self.trace_view.waterfall)
        QWidget.setTabOrder(self.trace_view.waterfall, self.source_bar.example_selector)

    def _window_action(self, name: str, shortcut: str, callback) -> QAction:
        action = QAction(self)
        action.setObjectName(name)
        action.setShortcut(QKeySequence(shortcut))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(callback)
        self.addAction(action)
        return action

    def load_example(self, example_id: str) -> bool:
        """Parse and activate a bundled example, preserving state on errors."""
        focused = self.focusWidget()
        try:
            trace = load_bundled_example(example_id)
            name = next(example.title for example in EXAMPLES
                         if example.id == example_id)
        except Exception as exc:
            self._show_error(f"Unable to load example: {exc}", focused)
            return False
        self._replace_source(trace, name, example_id)
        return True

    def open_trace(self, path: Path) -> bool:
        """Parse a file before replacing the active session."""
        focused = self.focusWidget()
        try:
            path = Path(path)
            trace = load_trace(path)
        except Exception as exc:
            self._show_error(f"Unable to load trace: {exc}", focused)
            return False
        self._replace_source(trace, path.name, None)
        return True

    def _replace_source(self, trace, name: str, example_id: str | None) -> None:
        self._session.replace(trace, name, example_id=example_id)
        self.trace_view.refresh()
        self._set_tab_order()
        self.source_bar.set_source(trace, name, example_id)
        self.setWindowTitle(f"accessible-observability — {name}")
        self._focus_region = 1
        self.trace_view.focus_waterfall()
        self._announce_status(f"Loaded {name}")

    def _choose_trace(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open OTLP trace", "", "JSON files (*.json);;All files (*)")
        if path:
            self.open_trace(Path(path))

    def _apply_settings(self, settings) -> None:
        self._session.apply_settings(settings)
        self._announce_status("Sound settings applied")

    def _preview_sound(self) -> None:
        self._session.preview()
        self._announce_status("Start sound")

    def _stop_sound(self) -> None:
        self._session.silence()
        self._announce_status("Sound stopped")

    def _announce_status(self, text: str) -> None:
        self.window_status.setText(text)
        self.window_status.setAccessibleName(text)
        QAccessible.updateAccessibility(
            QAccessibleEvent(self.window_status, QAccessible.Event.NameChanged))

    def _show_error(self, text: str, focused: QWidget | None = None) -> None:
        self._announce_status(text)
        if focused is not None:
            focused.setFocus(Qt.FocusReason.OtherFocusReason)

    def _focus_index(self) -> int:
        focused = self.focusWidget()
        if focused is not None:
            if self.source_bar is focused or self.source_bar.isAncestorOf(focused):
                return 0
            if focused is self.trace_view.slider:
                return 2
            if focused is self.trace_view.waterfall:
                return 1
            if self.parameters.isAncestorOf(focused):
                return 3
        return self._focus_region

    def _cycle_focus_forward(self) -> None:
        self._set_focus_region((self._focus_index() + 1) % 4)

    def _cycle_focus_backward(self) -> None:
        self._set_focus_region((self._focus_index() - 1) % 4)

    def _set_focus_region(self, index: int) -> None:
        self._focus_region = index
        if index == 0:
            self.source_bar.focus_source()
        elif index == 1:
            self.trace_view.focus_waterfall()
        elif index == 2:
            self.trace_view.focus_slider()
        else:
            self.parameters.focus_parameters()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._closed:
            self._closed = True
            self._session.close()
        super().closeEvent(event)
