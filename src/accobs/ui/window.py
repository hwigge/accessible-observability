"""Keyboard-first scrub window. The slider IS the instrument."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (QLabel, QMainWindow, QSlider, QVBoxLayout,
                               QWidget)

from accobs.scrub.controller import Controller

_SLIDER_STEPS = 1000


class MainWindow(QMainWindow):
    def __init__(self, controller: Controller, trace_name: str) -> None:
        super().__init__()
        self._controller = controller
        self.setWindowTitle(f"accessible-observability — {trace_name}")

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, _SLIDER_STEPS)
        self._slider.setSingleStep(1)          # arrow keys: 1/1000 of the trace
        self._slider.setPageStep(50)           # PgUp/PgDn: 5%
        self._slider.setAccessibleName("Trace position")
        self._slider.setAccessibleDescription(
            "Arrow keys scrub the trace in either direction; "
            "Page Up and Page Down jump; Home and End go to the trace edges")
        self._slider.valueChanged.connect(self._on_slider)

        self._status = QLabel("— gap —")
        self._status.setAccessibleName("Spans under cursor")
        self._status.setAccessibleDescription(
            "Lists the spans playing at the current scrub position, or a gap")
        self._status.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(self._slider)
        layout.addWidget(self._status)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self._slider.setFocus()
        self._prev_value = 0
        self._on_slider(0)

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
        self._status.setText(text)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._controller.close()
        super().closeEvent(event)
