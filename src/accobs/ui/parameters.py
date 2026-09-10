"""Accessible draft and apply controls for sound parameters."""
from decimal import Decimal

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAccessible, QAccessibleEvent
from PySide6.QtWidgets import (QDoubleSpinBox, QFormLayout, QGroupBox, QLabel,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from accobs.settings import NUMERIC_FIELDS, SoundSettings


class ParametersPanel(QWidget):
    """Edit a draft of :class:`SoundSettings`, applying it as one value."""

    settings_applied = Signal(object)
    preview_requested = Signal()
    silence_requested = Signal()

    def __init__(self, settings: SoundSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._applied = settings
        self._draft_values: dict[str, float | int] = {}
        form = QFormLayout()
        for spec in NUMERIC_FIELDS:
            field = spec.name
            meta = spec.metadata
            if isinstance(spec.default, int):
                editor = self._integer(field, meta["label"], meta["minimum"],
                                       meta["maximum"], spec.default, meta["suffix"])
            else:
                editor = self._double(field, meta["label"], meta["minimum"],
                                      meta["maximum"], spec.default, meta["suffix"],
                                      meta["step"])
            setattr(self, field, editor)
            form.addRow(meta["label"], editor)
            with QSignalBlocker(editor):
                if isinstance(editor, QDoubleSpinBox):
                    editor.setDecimals(self._decimal_places(getattr(settings, field)))
                editor.setValue(getattr(settings, field))
            self._draft_values[field] = getattr(settings, field)
            self._update_precision_hint(field)
            editor.valueChanged.connect(
                lambda value, field=field: self._remember_edit(field, value))

        self.apply_settings = QPushButton("Apply")
        self.apply_settings.setObjectName("apply_settings")
        self.apply_settings.setAccessibleName("Apply sound settings")
        self.apply_settings.clicked.connect(self._apply)
        self.reset_settings = QPushButton("Reset defaults")
        self.reset_settings.setObjectName("reset_settings")
        self.reset_settings.setAccessibleName("Reset sound settings")
        self.reset_settings.clicked.connect(self._reset)
        self.preview_sound = QPushButton("Start sound")
        self.preview_sound.setObjectName("preview_sound")
        self.preview_sound.setAccessibleName("Start sound")
        self.preview_sound.clicked.connect(self.preview_requested)
        self.stop_sound = QPushButton("Stop sound")
        self.stop_sound.setObjectName("stop_sound")
        self.stop_sound.setAccessibleName("Stop sound")
        self.stop_sound.clicked.connect(self.silence_requested)

        self.parameters_error = QLabel("")
        self.parameters_error.setObjectName("parameters_error")
        self.parameters_error.setAccessibleName("Parameter error")
        self.parameters_error.setWordWrap(True)
        self.parameters_error.setTextFormat(Qt.TextFormat.PlainText)

        actions = QVBoxLayout()
        actions.addWidget(self.apply_settings)
        actions.addWidget(self.reset_settings)
        actions.addWidget(self.preview_sound)
        actions.addWidget(self.stop_sound)
        box = QGroupBox("Sound parameters")
        box.setAccessibleName("Sound parameters")
        layout = QVBoxLayout(box)
        layout.addLayout(form)
        layout.addWidget(self.parameters_error)
        layout.addLayout(actions)
        outer = QVBoxLayout(self)
        outer.addWidget(box)

    @staticmethod
    def _double(name: str, label: str, minimum: float, maximum: float,
                value: float, suffix: str, step: float) -> QDoubleSpinBox:
        editor = QDoubleSpinBox()
        editor.setObjectName(name)
        editor.setRange(minimum, maximum)
        editor.setDecimals(2)
        editor.setSingleStep(step)
        editor.setValue(value)
        editor.setSuffix(suffix)
        editor.setMaximumWidth(180)
        editor.setAccessibleName(label)
        return editor

    @staticmethod
    def _integer(name: str, label: str, minimum: int, maximum: int,
                 value: int, suffix: str) -> QSpinBox:
        editor = QSpinBox()
        editor.setObjectName(name)
        editor.setRange(minimum, maximum)
        editor.setValue(value)
        editor.setSuffix(suffix)
        editor.setAccessibleName(label)
        return editor

    @property
    def settings(self) -> SoundSettings:
        return self._applied

    @staticmethod
    def _decimal_places(value: float) -> int:
        exponent = Decimal(repr(value)).as_tuple().exponent
        return max(2, -exponent if exponent < 0 else 0)

    def _draft(self) -> SoundSettings:
        return SoundSettings(
            **self._draft_values,
        )

    def _remember_edit(self, field: str, value: float | int) -> None:
        self._draft_values[field] = value
        self._update_precision_hint(field)

    def _update_precision_hint(self, field: str) -> None:
        editor = getattr(self, field)
        if not isinstance(editor, QDoubleSpinBox):
            return
        value = self._draft_values[field]
        if editor.value() != value:
            hint = f"Exact value used on Apply: {value!r}"
            editor.setToolTip(hint)
            editor.setAccessibleDescription(hint)
        else:
            editor.setToolTip("")
            editor.setAccessibleDescription("")

    def _announce_error(self, message: str) -> None:
        self.parameters_error.setText(f"Unable to apply settings: {message}")
        self.parameters_error.setAccessibleName(self.parameters_error.text())
        QAccessible.updateAccessibility(
            QAccessibleEvent(self.parameters_error, QAccessible.Event.NameChanged))

    def _apply(self) -> None:
        try:
            settings = self._draft()
        except ValueError as error:
            self._announce_error(str(error))
            return
        self._applied = settings
        self.parameters_error.clear()
        self.parameters_error.setAccessibleName("Parameter error")
        self.settings_applied.emit(settings)

    def _reset(self) -> None:
        settings = SoundSettings()
        fields = [spec.name for spec in NUMERIC_FIELDS]
        self._draft_values = {field: getattr(settings, field) for field in fields}
        for field in fields:
            with QSignalBlocker(getattr(self, field)):
                getattr(self, field).setValue(getattr(settings, field))
            self._update_precision_hint(field)
        self.parameters_error.clear()
        self.parameters_error.setAccessibleName("Parameter error")

    def focus_parameters(self) -> None:
        self.base_frequency.setFocus(Qt.FocusReason.OtherFocusReason)
