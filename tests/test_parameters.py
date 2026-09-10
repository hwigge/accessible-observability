from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from accobs.settings import SoundSettings
from accobs.ui.parameters import ParametersPanel


def test_all_editors_have_labels_bounds_units_and_accessible_names(qapp):
    panel = ParametersPanel(SoundSettings())

    assert panel.base_frequency.objectName() == "base_frequency"
    assert panel.base_frequency.minimum() == 55
    assert panel.base_frequency.maximum() == 880
    assert panel.base_frequency.suffix() == " Hz"
    assert panel.depth_step.objectName() == "depth_step"
    assert panel.depth_step.minimum() == 0
    assert panel.depth_step.maximum() == 12
    assert panel.depth_step.suffix() == " semitones"
    assert panel.min_note.objectName() == "min_note"
    assert panel.min_note.minimum() == 0.02
    assert panel.min_note.maximum() == 2.0
    assert panel.min_note.suffix() == " s"
    assert panel.max_note.objectName() == "max_note"
    assert panel.max_note.minimum() == 0.02
    assert panel.max_note.maximum() == 5.0
    assert panel.max_note.suffix() == " s"
    for name in ("pan_range", "volume", "context_level"):
        editor = getattr(panel, name)
        assert editor.objectName() == name
        assert editor.minimum() == 0.0
        assert editor.maximum() == 1.0
        assert editor.accessibleName()


def test_apply_emits_validated_settings_and_keeps_applied_value(qapp):
    initial = SoundSettings()
    panel = ParametersPanel(initial)
    applied = []
    panel.settings_applied.connect(applied.append)
    panel.base_frequency.setValue(440)
    panel.depth_step.setValue(7)
    panel.min_note.setValue(0.12)
    panel.max_note.setValue(2.5)
    panel.pan_range.setValue(0.4)
    panel.volume.setValue(0.4)
    panel.context_level.setValue(0.7)
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)

    assert applied == [SoundSettings(
        base_frequency=440,
        depth_step=7,
        min_note=0.12,
        max_note=2.5,
        pan_range=0.4,
        volume=0.4,
        context_level=0.7,
    )]
    assert panel.settings == applied[0]


def test_panel_populates_draft_from_supplied_applied_settings(qapp):
    settings = SoundSettings(
        base_frequency=440,
        depth_step=9,
        min_note=0.12,
        max_note=2.5,
        pan_range=0.4,
        volume=0.6,
        context_level=0.7,
    )
    panel = ParametersPanel(settings)

    assert panel.base_frequency.value() == settings.base_frequency
    assert panel.depth_step.value() == settings.depth_step
    assert panel.min_note.value() == settings.min_note
    assert panel.max_note.value() == settings.max_note
    assert panel.pan_range.value() == settings.pan_range
    assert panel.volume.value() == settings.volume
    assert panel.context_level.value() == settings.context_level


def test_reset_defaults_changes_draft_without_emitting_or_changing_applied(qapp):
    panel = ParametersPanel(SoundSettings())
    applied = []
    panel.settings_applied.connect(applied.append)
    panel.volume.setValue(0.3)
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)
    panel.volume.setValue(0.8)
    QTest.mouseClick(panel.reset_settings, Qt.MouseButton.LeftButton)

    assert applied == [SoundSettings(volume=0.3)]
    assert panel.reset_settings.text() == "Reset defaults"
    assert panel.volume.value() == SoundSettings().volume
    assert panel.settings.volume == 0.3


def test_untouched_apply_preserves_high_precision_supplied_settings(qapp):
    settings = SoundSettings(
        base_frequency=220.123456789,
        min_note=0.023456,
        volume=1e-40,
    )
    panel = ParametersPanel(settings)
    applied = []
    panel.settings_applied.connect(applied.append)

    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)

    assert applied == [settings]
    assert panel.base_frequency.decimals() >= 9
    assert panel.min_note.decimals() >= 6
    assert panel.volume.decimals() >= 40
    assert panel.volume.maximumWidth() <= 200


def test_untouched_minimum_subnormal_survives_apply_and_edits_then_reset(qapp):
    settings = SoundSettings(volume=5e-324)
    panel = ParametersPanel(settings)
    applied = []
    panel.settings_applied.connect(applied.append)

    assert "5e-324" in panel.volume.toolTip()
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)
    assert applied == [settings]

    panel.volume.setValue(0.4)
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)
    assert applied[-1] == SoundSettings(volume=0.4)

    panel.volume.setValue(0.6)
    QTest.mouseClick(panel.reset_settings, Qt.MouseButton.LeftButton)
    assert panel.settings == SoundSettings(volume=0.4)
    assert applied == [settings, SoundSettings(volume=0.4)]
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)
    assert applied[-1] == SoundSettings()


def test_invalid_minimum_maximum_preserves_applied_settings_and_announces_error(qapp):
    panel = ParametersPanel(SoundSettings())
    applied = []
    panel.settings_applied.connect(applied.append)
    panel.max_note.setValue(0.5)
    panel.min_note.setValue(1.0)
    QTest.mouseClick(panel.apply_settings, Qt.MouseButton.LeftButton)

    assert applied == []
    assert panel.settings == SoundSettings()
    assert panel.parameters_error.text()
    assert panel.parameters_error.accessibleName() == panel.parameters_error.text()


def test_preview_and_stop_emit_and_focus_parameters_targets_first_editor(qapp):
    panel = ParametersPanel(SoundSettings())
    panel.show()
    previewed = []
    silenced = []
    panel.preview_requested.connect(lambda: previewed.append(True))
    panel.silence_requested.connect(lambda: silenced.append(True))
    QTest.mouseClick(panel.preview_sound, Qt.MouseButton.LeftButton)
    QTest.mouseClick(panel.stop_sound, Qt.MouseButton.LeftButton)
    panel.focus_parameters()
    qapp.processEvents()

    assert previewed == [True]
    assert silenced == [True]
    assert panel.base_frequency.hasFocus()
