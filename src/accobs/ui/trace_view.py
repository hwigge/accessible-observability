"""Trace-bound waterfall, scrub slider and accessible status coordination."""
from PySide6.QtCore import QSignalBlocker, QTimer, Qt, Signal
from PySide6.QtGui import QAccessible, QAccessibleEvent, QKeyEvent
from PySide6.QtWidgets import (QLabel, QScrollArea, QSlider, QVBoxLayout,
                               QWidget)

from accobs.session import Session
from accobs.trace.model import Span
from accobs.ui.layout import ROW_H, tree_order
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


class _TraceSlider(QSlider):
    """Slider whose fine steps are delegated before Qt rounds its value."""

    fine_step_requested = Signal(int)
    seek_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._tab_target: QWidget | None = None

    def set_tab_target(self, target: QWidget) -> None:
        self._tab_target = target

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: A002 - Qt API
        return False

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right,
                           Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.fine_step_requested.emit(
                -1 if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Down) else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown,
                           Qt.Key.Key_Home, Qt.Key.Key_End):
            if event.key() == Qt.Key.Key_PageUp:
                value = self.value() - self.pageStep()
            elif event.key() == Qt.Key.Key_PageDown:
                value = self.value() + self.pageStep()
            elif event.key() == Qt.Key.Key_Home:
                value = self.minimum()
            else:
                value = self.maximum()
            value = max(self.minimum(), min(self.maximum(), value))
            with QSignalBlocker(self):
                self.setValue(value)
            self.seek_requested.emit(value)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            if self._tab_target is not None:
                self._tab_target.setFocus()
            event.accept()
            return
        super().keyPressEvent(event)


class TraceView(QWidget):
    """Own the widgets and controller wiring for the active trace."""

    focus_changed = Signal(object)
    bumped = Signal(str)

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("trace_view")
        self._session = session
        self._waterfall: Waterfall | None = None
        self._slider: _TraceSlider | None = None
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._reveal_row)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName("trace_scroll_area")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._status = QLabel("— gap —", self)
        self._status.setObjectName("trace_status")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setAccessibleName("Spans under cursor")
        self._status.setAccessibleDescription(
            "Lists the spans playing at the current scrub position, or a gap")
        self._status.setWordWrap(True)

        self._layout = QVBoxLayout(self)
        self._layout.addWidget(self._scroll_area, stretch=1)
        self._layout.addWidget(self._status)
        self.refresh()

    @property
    def waterfall(self) -> Waterfall:
        if self._waterfall is None:
            raise RuntimeError("TraceView has no active trace")
        return self._waterfall

    @property
    def slider(self) -> QSlider:
        if self._slider is None:
            raise RuntimeError("TraceView has no active trace")
        return self._slider

    @property
    def status(self) -> QLabel:
        return self._status

    @property
    def scroll_area(self) -> QScrollArea:
        return self._scroll_area

    def refresh(self) -> None:
        """Rebuild trace-bound controls after ``Session.replace``.

        Session replacement has already positioned the new controller's
        cursor. Constructing these widgets only connects signals, so refresh
        does not produce an audio update or navigation gesture.
        """
        trace = self._session.trace
        controller = self._session.controller
        navigator = self._session.navigator
        if trace is None or controller is None or navigator is None:
            self._remove_trace_widgets()
            self._status.setText("No trace loaded")
            self._status.setAccessibleName("No trace loaded")
            return

        self._remove_trace_widgets()
        waterfall = Waterfall(trace, navigator, controller,
                              on_escape=self.focus_slider)
        waterfall.setObjectName("trace_waterfall")
        waterfall.focus_changed.connect(self._on_focus)
        waterfall.bumped.connect(self._on_bump)

        slider = _TraceSlider(self)
        slider.setObjectName("trace_slider")
        slider.setRange(0, _SLIDER_STEPS)
        slider.setSingleStep(1)
        slider.setPageStep(50)
        slider.setAccessibleName("Trace position")
        slider.setAccessibleDescription(
            "Right/Up and Left/Down scrub the trace; Page Up and Page Down "
            "jump; Home and End go to the trace edges; Tab returns to "
            "the trace waterfall")
        slider.set_tab_target(waterfall)
        slider.valueChanged.connect(self._on_slider)
        slider.fine_step_requested.connect(self._on_fine_step)
        slider.seek_requested.connect(self._on_slider)

        self._waterfall = waterfall
        self._slider = slider
        self._layout.insertWidget(1, slider)
        self._scroll_area.setWidget(waterfall)
        self.sync_cursor()
        self._on_focus(navigator.focus)
        self.focus_waterfall()

    def _remove_trace_widgets(self) -> None:
        self._reveal_timer.stop()
        old_waterfall = self._waterfall
        old_slider = self._slider
        self._waterfall = None
        self._slider = None
        if old_waterfall is not None:
            try:
                old_waterfall.focus_changed.disconnect(self._on_focus)
            except (RuntimeError, TypeError):
                pass
            try:
                old_waterfall.bumped.disconnect(self._on_bump)
            except (RuntimeError, TypeError):
                pass
            if self._scroll_area.widget() is old_waterfall:
                self._scroll_area.setWidget(None)
            old_waterfall.setParent(None)
            old_waterfall.deleteLater()
        if old_slider is not None:
            self._layout.removeWidget(old_slider)
            try:
                old_slider.valueChanged.disconnect(self._on_slider)
            except (RuntimeError, TypeError):
                pass
            try:
                old_slider.fine_step_requested.disconnect(self._on_fine_step)
            except (RuntimeError, TypeError):
                pass
            old_slider.seek_requested.disconnect(self._on_slider)
            old_slider.setParent(None)
            old_slider.deleteLater()

    def focus_waterfall(self) -> None:
        self.waterfall.setFocus()

    def focus_slider(self) -> None:
        self.slider.setFocus()

    def sync_cursor(self) -> None:
        """Reflect the controller cursor without feeding the slider back."""
        trace = self._session.trace
        controller = self._session.controller
        if trace is None or controller is None or self._slider is None:
            return
        total_ns = trace.end_ns - trace.start_ns
        value = 0 if total_ns <= 0 else (
            (controller.cursor.pos_ns - trace.start_ns) * _SLIDER_STEPS
            // total_ns)
        with QSignalBlocker(self._slider):
            self._slider.setValue(max(0, min(_SLIDER_STEPS, value)))
        self.waterfall.update()

    def _on_fine_step(self, direction: int) -> None:
        controller = self._session.controller
        trace = self._session.trace
        if controller is None or trace is None:
            return
        delta_ns = max(1, (trace.end_ns - trace.start_ns) // _SLIDER_STEPS)
        controller.scrub_to(controller.cursor.pos_ns + direction * delta_ns)
        self.sync_cursor()
        self._announce_cursor(self.slider)

    def _on_slider(self, value: int) -> None:
        controller = self._session.controller
        trace = self._session.trace
        if controller is None or trace is None:
            return
        total_ns = trace.end_ns - trace.start_ns
        target = trace.start_ns + total_ns * value // _SLIDER_STEPS
        controller.seek(target)
        self._announce_cursor(self.slider)
        self.waterfall.update()

    def _span_text(self, span: Span) -> str:
        duration_ms = (span.end_ns - span.start_ns) / 1e6
        return (f"{span.service}: {span.name} — {duration_ms:.2f} ms"
                f"{' — ERROR' if span.error else ''}")

    def _announce(self, text: str, focused: QWidget) -> None:
        self._status.setText(text)
        self._status.setAccessibleName(text)
        for widget in (self._status, focused):
            QAccessible.updateAccessibility(
                QAccessibleEvent(widget, QAccessible.Event.NameChanged))

    def _announce_cursor(self, focused: QWidget) -> None:
        controller = self._session.controller
        if controller is None:
            return
        spans = controller.current_spans()
        text = (" + ".join(
            f"{span.service}: {span.name}"
            f"{' [ERROR]' if span.error else ''}" for span in spans)
                if spans else "— gap —")
        self._announce(text, focused)

    def _on_focus(self, span: Span) -> None:
        self.sync_cursor()
        text = self._span_text(span)
        self.waterfall.setAccessibleName(text)
        self._announce(text, self.waterfall)
        self._reveal_timer.start(0)
        self.focus_changed.emit(span)

    def _reveal_row(self) -> None:
        """Coalesce focus changes and reveal the current row after layout."""
        trace = self._session.trace
        navigator = self._session.navigator
        if trace is not None and navigator is not None and self._waterfall is not None:
            rendered = tree_order(trace)
            if navigator.focus in rendered:
                row = rendered.index(navigator.focus)
                x = int(self.waterfall.time_x(navigator.focus.start_ns))
                self._scroll_area.ensureVisible(x, row * ROW_H, 4, ROW_H)

    def _on_bump(self, reason: str) -> None:
        navigator = self._session.navigator
        if navigator is None:
            return
        message = _BUMP_MESSAGES.get(reason, "Cannot move there")
        text = f"{message} — {self._span_text(navigator.focus)}"
        self.waterfall.setAccessibleName(text)
        self._announce(text, self.waterfall)
        self.bumped.emit(reason)
