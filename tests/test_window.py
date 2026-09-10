import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from accobs.examples import load_example
from accobs.session import Session
from accobs.settings import SoundSettings
from accobs.sound.engine import SilentEngine
from accobs.trace.model import Span, Trace
from accobs.ui.window import MainWindow


@pytest.fixture(autouse=True)
def close_windows(qapp):
    yield
    for widget in qapp.topLevelWidgets():
        if isinstance(widget, MainWindow):
            widget.close()
            widget.deleteLater()
    qapp.processEvents()


def make_session():
    engine = SilentEngine()
    session = Session(engine, SoundSettings())
    session.replace(load_example("checkout"), "Checkout", example_id="checkout")
    return session, engine


def custom_document(name: str = "custom") -> dict:
    return {
        "resourceSpans": [{
            "resource": {"attributes": [{
                "key": "service.name",
                "value": {"stringValue": "svc"},
            }]},
            "scopeSpans": [{"spans": [{
                "traceId": "trace",
                "spanId": "root",
                "name": name,
                "startTimeUnixNano": 10,
                "endTimeUnixNano": 20,
            }]}],
        }],
    }


def write_trace(tmp_path, name="custom"):
    path = tmp_path / "<literal>.json"
    path.write_text(json.dumps(custom_document(name)), encoding="utf-8")
    return path


def test_window_composes_source_trace_parameters_and_persistent_audio_status(qapp):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent (requested); output: automatic")
    window.show()
    window.activateWindow()
    qapp.processEvents()

    assert window.source_bar.source_summary.text().startswith("Checkout")
    assert window.source_bar.example_description.text()
    assert window.trace_view.waterfall.objectName() == "trace_waterfall"
    assert window.parameters.base_frequency.objectName() == "base_frequency"
    assert "Audio: silent" in window.audio_status.text()
    assert "F6" in window.keyboard_help.text()

    window.close()


def test_examples_and_custom_file_switch_in_one_window_preserve_engine_and_settings(
        qapp, tmp_path):
    session, engine = make_session()
    window = MainWindow(session, "Audio: active")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    settings = SoundSettings(base_frequency=440)
    window.parameters.base_frequency.setValue(440)
    QTest.mouseClick(window.parameters.apply_settings, Qt.MouseButton.LeftButton)
    old_engine = session.engine

    assert window.load_example("fanout") is True
    assert session.engine is old_engine is engine
    assert session.example_id == "fanout"
    assert window.source_bar.example_selector.currentData() == "fanout"
    assert session.settings == settings
    assert window.trace_view.waterfall.hasFocus()

    path = write_trace(tmp_path, "<b>literal</b>")
    assert window.open_trace(path) is True
    assert session.example_id is None
    assert session.name == "<literal>.json"
    assert window.source_bar.example_description.text() == ""
    assert window.source_bar.source_summary.text().startswith("<literal>.json")
    assert window.source_bar.source_summary.text() == window.source_bar.source_summary.accessibleName()
    assert window.trace_view.waterfall.hasFocus()
    assert session.settings == settings

    window.close()


def test_invalid_file_preserves_trace_cursor_settings_and_focus(qapp, tmp_path):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    session.controller.seek(123456789)
    window.parameters.volume.setValue(0.4)
    QTest.mouseClick(window.parameters.apply_settings, Qt.MouseButton.LeftButton)
    window.parameters.focus_parameters()
    qapp.processEvents()
    assert window.parameters.base_frequency.hasFocus()
    old_trace = session.trace
    old_cursor = session.controller.cursor.pos_ns
    old_settings = session.settings

    invalid = tmp_path / "broken.json"
    invalid.write_text("{broken", encoding="utf-8")
    assert window.open_trace(invalid) is False

    assert session.trace is old_trace
    assert session.controller.cursor.pos_ns == old_cursor
    assert session.settings == old_settings
    assert window.parameters.base_frequency.hasFocus()
    assert "Unable to load" in window.window_status.text()
    assert "Unable to load" in window.window_status.accessibleName()
    assert "Audio: silent" in window.audio_status.text()

    window.close()


def test_unapplied_draft_survives_successful_swap_and_failed_load(qapp, tmp_path):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    window.parameters.base_frequency.setValue(440)
    window.parameters.volume.setValue(0.35)
    assert session.settings == SoundSettings()

    assert window.load_example("fanout") is True
    assert window.parameters.base_frequency.value() == 440
    assert window.parameters.volume.value() == 0.35
    assert session.settings == SoundSettings()

    invalid = tmp_path / "invalid.json"
    invalid.write_text("not json", encoding="utf-8")
    assert window.open_trace(invalid) is False
    assert window.parameters.base_frequency.value() == 440
    assert window.parameters.volume.value() == 0.35
    assert session.settings == SoundSettings()
    window.close()


def test_cancelled_file_dialog_is_a_no_op(qapp, monkeypatch):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    old_trace = session.trace
    old_status = window.window_status.text()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: ("", ""))

    QTest.mouseClick(window.source_bar.open_trace, Qt.MouseButton.LeftButton)

    assert session.trace is old_trace
    assert window.window_status.text() == old_status
    window.close()


def test_cancelled_dialog_preserves_session_cursor_focus_settings_and_draft(
        qapp, monkeypatch):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    window.parameters.base_frequency.setValue(440)
    QTest.mouseClick(window.parameters.apply_settings, Qt.MouseButton.LeftButton)
    window.parameters.volume.setValue(0.35)
    window.parameters.focus_parameters()
    qapp.processEvents()
    session.controller.seek(5000)
    old_trace = session.trace
    old_name = session.name
    old_example_id = session.example_id
    old_cursor = session.controller.cursor.pos_ns
    old_settings = session.settings
    old_status = window.window_status.text()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: ("", ""))

    QTest.keyClick(window, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()

    assert session.trace is old_trace
    assert session.name == old_name
    assert session.example_id == old_example_id
    assert session.controller.cursor.pos_ns == old_cursor
    assert session.settings == old_settings
    assert window.parameters.volume.value() == 0.35
    assert window.parameters.base_frequency.hasFocus()
    assert window.window_status.text() == old_status
    window.close()


def test_ctrl_o_activates_dialog_and_replaces_source(qapp, monkeypatch, tmp_path):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    path = write_trace(tmp_path, "opened")
    calls = []

    def choose_file(parent, title, directory, filters):
        calls.append((parent, title, directory, filters))
        return str(path), "JSON files (*.json)"

    monkeypatch.setattr(QFileDialog, "getOpenFileName", choose_file)
    QTest.keyClick(window, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()

    assert calls and calls[0][0] is window
    assert session.name == path.name
    assert session.example_id is None
    assert window.source_bar.example_description.text() == ""
    assert window.trace_view.waterfall.hasFocus()
    window.close()


def test_keyboard_activation_and_focus_regions_work_after_source_change(qapp):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    assert window.load_example("error-cascade") is True
    qapp.processEvents()

    QTest.keyClick(window, Qt.Key.Key_F6)
    assert window.trace_view.slider.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6)
    assert window.parameters.base_frequency.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6)
    assert window.source_bar.example_selector.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6)
    assert window.trace_view.waterfall.hasFocus()

    QTest.keyClick(window, Qt.Key.Key_F6, Qt.KeyboardModifier.ShiftModifier)
    assert window.source_bar.example_selector.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6, Qt.KeyboardModifier.ShiftModifier)
    assert window.parameters.base_frequency.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6, Qt.KeyboardModifier.ShiftModifier)
    assert window.trace_view.slider.hasFocus()
    QTest.keyClick(window, Qt.Key.Key_F6, Qt.KeyboardModifier.ShiftModifier)
    assert window.trace_view.waterfall.hasFocus()

    window.close()


def test_apply_preview_stop_actions_use_session_and_keep_audio_status(qapp):
    session, engine = make_session()
    window = MainWindow(session, "Audio: active")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    window.parameters.base_frequency.setValue(330)
    window.parameters.apply_settings.setFocus()
    qapp.processEvents()
    QTest.keyClick(window.parameters.apply_settings, Qt.Key.Key_Space)
    assert session.settings.base_frequency == 330

    window.parameters.preview_sound.setFocus()
    qapp.processEvents()
    QTest.keyClick(window.parameters.preview_sound, Qt.Key.Key_Space)
    assert engine.gestures
    window.parameters.stop_sound.setFocus()
    qapp.processEvents()
    QTest.keyClick(window.parameters.stop_sound, Qt.Key.Key_Space)
    assert engine.updates[-1] == frozenset()
    assert window.audio_status.text() == "Audio: active"
    assert window.window_status.text()

    window.close()


def test_sound_actions_preserve_navigator_focus_and_cursor(qapp):
    session, _ = make_session()
    window = MainWindow(session, "Audio: active")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    QTest.keyClick(window.trace_view.waterfall, Qt.Key.Key_Right)
    focused_id = session.navigator.focus.span_id
    session.controller.seek(3500)
    cursor = session.controller.cursor.pos_ns
    window.parameters.base_frequency.setValue(330)

    QTest.mouseClick(window.parameters.apply_settings, Qt.MouseButton.LeftButton)
    assert session.navigator.focus.span_id == focused_id
    assert session.controller.cursor.pos_ns == cursor
    QTest.mouseClick(window.parameters.preview_sound, Qt.MouseButton.LeftButton)
    assert session.navigator.focus.span_id == focused_id
    assert session.controller.cursor.pos_ns == cursor
    QTest.mouseClick(window.parameters.stop_sound, Qt.MouseButton.LeftButton)
    assert session.navigator.focus.span_id == focused_id
    assert session.controller.cursor.pos_ns == cursor
    window.close()


def test_close_calls_session_close_once(qapp):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.close()
    window.close()
    assert session._closed is True


def test_ordinary_tab_order_is_stable_across_replacements(qapp):
    session, _ = make_session()
    window = MainWindow(session, "Audio: silent")
    window.show()
    window.activateWindow()
    qapp.processEvents()
    for example in (None, "fanout", "checkout", "error-cascade"):
        if example:
            window.load_example(example)
            qapp.processEvents()
        window.source_bar.open_trace.setFocus()
        QTest.keyClick(window.source_bar.open_trace, Qt.Key.Key_Tab)
        assert window.trace_view.slider.hasFocus()
        QTest.keyClick(window.trace_view.slider, Qt.Key.Key_Tab)
        assert window.trace_view.waterfall.hasFocus()
        window.parameters.base_frequency.setFocus()
        QTest.keyClick(window.parameters.base_frequency, Qt.Key.Key_Tab)
        assert window.parameters.depth_step.hasFocus()
        QTest.keyClick(window.parameters.depth_step, Qt.Key.Key_Backtab)
        assert window.parameters.base_frequency.hasFocus()
        QTest.keyClick(window.parameters.base_frequency, Qt.Key.Key_Backtab)
        assert window.trace_view.slider.hasFocus()
        QTest.keyClick(window.trace_view.slider, Qt.Key.Key_Backtab)
        assert window.trace_view.waterfall.hasFocus()
    window.close()


@pytest.mark.parametrize("depth", [70, 1100])
@pytest.mark.parametrize("width", [1200, 760])
def test_deep_trace_paints_and_reveals_last_focus(qapp, monkeypatch, depth, width):
    import sys
    from PySide6.QtCore import QPoint
    from accobs.ui.layout import ROW_H, color_for_service
    from PySide6.QtGui import QColor
    from trace_fixtures import deep_trace

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error))
    session, _ = make_session()
    session.replace(deep_trace(depth), "Deep")
    window = MainWindow(session, "Audio: silent")
    window.resize(width, 760)
    window.show()
    qapp.processEvents()
    view = window.trace_view
    waterfall = view.waterfall
    assert waterfall._plot_width() >= waterfall.width() * 0.5
    QTest.keyClick(waterfall, Qt.Key.Key_End)
    qapp.processEvents()
    y = (depth - 1) * ROW_H + ROW_H // 2
    point = waterfall.mapTo(view.scroll_area.viewport(), QPoint(waterfall.width() // 2, y))
    assert view.scroll_area.viewport().rect().contains(point)
    # A root bar must actually be visible within the widget, not merely laid out.
    image = waterfall.grab().toImage()
    assert image.pixelColor(waterfall.width() - 10, ROW_H // 2) == QColor(
        *color_for_service("worker"))
    focus_x = int(waterfall.time_x(session.navigator.focus.start_ns))
    focus_point = waterfall.mapTo(view.scroll_area.viewport(), QPoint(focus_x, y))
    assert view.scroll_area.viewport().rect().contains(focus_point)
    # Sample beside the playhead, which is composited over the first bar pixel.
    assert image.pixelColor(focus_x + 1, y) == QColor(*color_for_service("worker"))
    QTest.mouseClick(waterfall, Qt.MouseButton.LeftButton,
                     pos=QPoint(focus_x, y - ROW_H))
    assert session.navigator.focus.span_id == str(depth - 2)
    window.close()
    window.deleteLater()
    qapp.processEvents()
    assert errors == []
