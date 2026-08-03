"""Keyboard-first scrub window. The slider IS the instrument."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QAccessibleEvent, QCloseEvent
from PySide6.QtWidgets import (QLabel, QMainWindow, QSlider, QVBoxLayout,
                               QWidget)

from accobs.scrub.controller import Controller
from accobs.scrub.navigator import Navigator
from accobs.trace.model import Span, Trace
from accobs.ui.waterfall import Waterfall

_SLIDER_STEPS = 1000

_BUMP_MESSAGES = {
    "no-next-sibling": "No next sibling",
    "no-prev-sibling": "No previous sibling",
    "no-children": "No children",
    "no-parent": "No parent — this is a root span",
    "at-end": "End of trace",
    "at-start": "Start of trace",
    "no-errors": "No error spans in this trace",
    "no-span-here": "No span on that row",
}


class MainWindow(QMainWindow):
    def __init__(self, controller: Controller, trace: Trace,
                 trace_name: str) -> None:
        super().__init__()
        self._controller = controller
        self.setWindowTitle(f"accessible-observability — {trace_name}")

        self._navigator = Navigator(trace)
        self._waterfall = Waterfall(trace, self._navigator, controller,
                                    on_escape=self._focus_slider)
        self._waterfall.focus_changed.connect(self._on_focus)
        self._waterfall.bumped.connect(self._on_bump)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, _SLIDER_STEPS)
        self._slider.setSingleStep(1)          # arrow keys: 1/1000 of the trace
        self._slider.setPageStep(50)           # PgUp/PgDn: 5%
        self._slider.setAccessibleName("Trace position")
        self._slider.setAccessibleDescription(
            "Arrow keys scrub the trace in either direction; "
            "Page Up and Page Down jump; Home and End go to the trace edges; "
            "Tab returns to the trace waterfall")
        self._slider.valueChanged.connect(self._on_slider)

        self._status = QLabel("— gap —")
        self._status.setAccessibleName("Spans under cursor")
        self._status.setAccessibleDescription(
            "Lists the spans playing at the current scrub position, or a gap")
        self._status.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(self._waterfall, stretch=1)
        layout.addWidget(self._slider)
        layout.addWidget(self._status)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self._prev_value = 0
        self._waterfall.setFocus()
        # The app opens in Navigate mode, so the first thing announced must be
        # the focused span in the focus format. Pushing a scrub update here
        # instead would both mis-format the status and leave Scrub-mode voices
        # sustaining with nothing in Navigate mode to release them.
        self._on_focus(self._navigator.focus)

    def _focus_slider(self) -> None:
        self._slider.setFocus()

    def _span_text(self, span: Span) -> str:
        duration_ms = (span.end_ns - span.start_ns) / 1e6
        return (f"{span.service}: {span.name} — {duration_ms:.2f} ms"
                f"{' — ERROR' if span.error else ''}")

    def _announce(self, text: str, focused: QWidget) -> None:
        """Publish `text` as both visible and accessible status.

        `setAccessibleName` wins over a label's own text in
        `QAccessibleWidget::text(Name)`, so leaving it unset in one slot pins
        the accessible name to whatever the other slot last wrote. Both slots
        set it, and both notify — a QLabel is neither focusable nor a live
        region, so without the event a screen reader is never told.
        """
        self._status.setText(text)
        self._status.setAccessibleName(text)
        for widget in (self._status, focused):
            QAccessible.updateAccessibility(
                QAccessibleEvent(widget, QAccessible.Event.NameChanged))

    def _on_focus(self, span: Span) -> None:
        text = self._span_text(span)
        self._waterfall.setAccessibleName(text)
        self._announce(text, self._waterfall)

    def _on_bump(self, reason: str) -> None:
        message = _BUMP_MESSAGES.get(reason, "Cannot move there")
        # Keep the focused span in the announcement: focus did not change, and
        # a name identical to the previous one may not be re-announced.
        text = f"{message} — {self._span_text(self._navigator.focus)}"
        self._waterfall.setAccessibleName(text)
        self._announce(text, self._waterfall)

    def _on_slider(self, value: int) -> None:
        cur = self._controller.cursor
        span_ns = cur.end_ns - cur.start_ns
        t_new = cur.start_ns + span_ns * value // _SLIDER_STEPS
        if abs(value - self._prev_value) == 1:
            self._controller.scrub_to(t_new)
        else:
            self._controller.seek(t_new)
        self._prev_value = value
        spans = self._controller.current_spans()
        if spans:
            text = " + ".join(
                f"{s.service}: {s.name}" + (" [ERROR]" if s.error else "")
                for s in spans)
        else:
            text = "— gap —"
        self._announce(text, self._slider)
        self._waterfall.update()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._controller.close()
        super().closeEvent(event)
