"""Keyboard-accessible source selection and source information."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAccessible, QAccessibleEvent
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QLabel,
                               QPushButton, QHBoxLayout, QVBoxLayout, QWidget)

from accobs.examples import EXAMPLES
from accobs.trace.model import Trace


class SourceBar(QWidget):
    """Choose a bundled example or ask the window to open a trace file."""

    example_requested = Signal(str)
    open_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.example_selector = QComboBox()
        self.example_selector.setObjectName("example_selector")
        self.example_selector.setAccessibleName("Example trace")
        self.example_selector.setAccessibleDescription(
            "Choose a bundled example; press Load example to open it")
        for example in EXAMPLES:
            self.example_selector.addItem(example.title, example.id)

        self.load_example = QPushButton("Load example")
        self.load_example.setObjectName("load_example")
        self.load_example.setAccessibleName("Load example")
        self.load_example.clicked.connect(
            lambda: self.example_requested.emit(self.example_selector.currentData()))

        self.open_trace = QPushButton("Open trace…")
        self.open_trace.setObjectName("open_trace")
        self.open_trace.setAccessibleName("Open trace file")
        self.open_trace.clicked.connect(self.open_requested)

        source_controls = QHBoxLayout()
        source_controls.addWidget(self.example_selector, stretch=1)
        source_controls.addWidget(self.load_example)
        source_controls.addWidget(self.open_trace)

        self.source_summary = QLabel("No trace loaded")
        self.source_summary.setObjectName("source_summary")
        self.source_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.source_summary.setAccessibleName("No trace loaded")
        self.source_summary.setWordWrap(True)

        self.example_description = QLabel("")
        self.example_description.setObjectName("example_description")
        self.example_description.setAccessibleName("Example description")
        self.example_description.setWordWrap(True)
        self.example_exercise = QLabel("")
        self.example_exercise.setObjectName("example_exercise")
        self.example_exercise.setAccessibleName("Example exercise")
        self.example_exercise.setWordWrap(True)

        story = QFormLayout()
        story.addRow("Description", self.example_description)
        story.addRow("Exercise", self.example_exercise)

        box = QGroupBox("Trace source")
        box.setAccessibleName("Trace source")
        layout = QVBoxLayout(box)
        layout.addLayout(source_controls)
        layout.addWidget(self.source_summary)
        layout.addLayout(story)
        outer = QVBoxLayout(self)
        outer.addWidget(box)

    def set_source(self, trace: Trace, name: str, example_id: str | None = None) -> None:
        """Display the loaded trace and, when applicable, its story guidance."""
        duration_ms = (trace.end_ns - trace.start_ns) / 1e6
        service_count = len({span.service for span in trace.spans})
        error_count = sum(span.error for span in trace.spans)
        service_word = "service" if service_count == 1 else "services"
        error_word = "error span" if error_count == 1 else "error spans"
        self.source_summary.setText(
            f"{name} — {len(trace.spans)} spans — {duration_ms:.2f} ms — "
            f"{service_count} {service_word} — {error_count} {error_word}")
        self.source_summary.setAccessibleName(self.source_summary.text())
        QAccessible.updateAccessibility(
            QAccessibleEvent(self.source_summary, QAccessible.Event.NameChanged))
        index = self.example_selector.findData(example_id)
        with QSignalBlocker(self.example_selector):
            self.example_selector.setCurrentIndex(index if index >= 0 else 0)
        if index >= 0:
            example = EXAMPLES[index]
            self.example_description.setText(example.description)
            self.example_description.setAccessibleName(example.description)
            self.example_exercise.setText(example.exercise)
            self.example_exercise.setAccessibleName(example.exercise)
        else:
            self.example_description.clear()
            self.example_description.setAccessibleName("Example description")
            self.example_exercise.clear()
            self.example_exercise.setAccessibleName("Example exercise")

    def focus_source(self) -> None:
        self.example_selector.setFocus(Qt.FocusReason.OtherFocusReason)
