from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollArea
from shiboken6 import isValid

from accobs.session import Session
from accobs.settings import SoundSettings
from accobs.sound.engine import SilentEngine
from accobs.trace.model import Span, Trace
from accobs.ui.trace_view import TraceView


def make_trace() -> Trace:
    return Trace(spans=(
        Span("root", None, "root", "api", 1000, 9000, False, 0),
        Span("narrow", "root", "fraud-check", "db", 2500, 2501, False, 1),
        Span("tail", "root", "tail", "db", 7000, 8000, True, 1),
    ))


def make_session(trace: Trace | None = None):
    engine = SilentEngine()
    session = Session(engine, SoundSettings())
    session.replace(trace or make_trace(), "Trace")
    return session, engine


def make_mixed_cycle_trace() -> Trace:
    return Trace(spans=(
        Span("root", None, "root", "api", 0, 100, False, 0),
        Span("x", "y", "x", "worker", 1, 10, False, 0),
        Span("y", "x", "y", "worker", 2, 8, False, 0),
    ))


def make_long_trace(count: int = 22) -> Trace:
    return Trace(spans=tuple(
        Span(f"span-{i}", None, f"span-{i}", "worker", i * 10,
             i * 10 + 5, False, 0) for i in range(count)))


def test_trace_view_owns_accessible_scrollable_waterfall_and_slider(qapp):
    session, _ = make_session()

    view = TraceView(session)

    assert isinstance(view.scroll_area, QScrollArea)
    assert view.waterfall.objectName() == "trace_waterfall"
    assert view.slider.objectName() == "trace_slider"
    assert view.status.objectName() == "trace_status"
    assert view.slider.minimum() == 0
    assert view.slider.maximum() == 1000
    assert view.layout().indexOf(view.slider) >= 0
    assert view.waterfall.accessibleName() == "api: root — 0.01 ms"


def test_navigation_focus_plays_once_syncs_slider_and_reveals_row(qapp):
    session, engine = make_session()
    view = TraceView(session)
    view.resize(320, 50)
    view.show()
    qapp.processEvents()
    engine.gestures.clear()

    QTest.keyClick(view.waterfall, Qt.Key.Key_End)
    qapp.processEvents()

    assert session.navigator.focus.span_id == "tail"
    assert len(engine.gestures) == 1
    assert view.slider.value() == (7000 - 1000) * 1000 // 8000
    assert "tail" in view.status.text()
    assert view.scroll_area.verticalScrollBar().value() > 0


def test_immediate_navigation_after_refresh_reveals_last_row_after_layout(qapp):
    session, _ = make_session()
    view = TraceView(session)
    view.resize(320, 550)
    view.show()
    qapp.processEvents()

    session.replace(make_long_trace(), "Long")
    view.refresh()
    QTest.keyClick(view.waterfall, Qt.Key.Key_End)
    qapp.processEvents()

    assert session.navigator.focus.span_id == "span-21"
    assert view.scroll_area.verticalScrollBar().value() == (
        view.scroll_area.verticalScrollBar().maximum())


def test_navigation_to_accepted_unrooted_cycle_updates_status_without_scroll_row(
        qapp):
    session, _ = make_session(make_mixed_cycle_trace())
    view = TraceView(session)
    focus = session.navigator.next_chronological()
    session.controller.focus(focus)

    view._on_focus(focus)

    assert session.navigator.focus.span_id == "x"
    assert session.controller.cursor.pos_ns == 1
    assert "x" in view.status.text()


def test_arrow_scrub_starts_at_actual_cursor_and_lands_on_one_ns_boundary(qapp):
    session, engine = make_session()
    view = TraceView(session)
    session.controller.seek(2496)
    engine.updates.clear()
    view.sync_cursor()
    view.focus_slider()

    QTest.keyClick(view.slider, Qt.Key.Key_Right)

    assert session.controller.cursor.pos_ns == 2500
    assert len(engine.updates) == 1
    assert view.slider.value() == (2500 - 1000) * 1000 // 8000

    QTest.keyClick(view.slider, Qt.Key.Key_Right)
    assert session.controller.cursor.pos_ns == 2508
    QTest.keyClick(view.slider, Qt.Key.Key_Left)

    assert session.controller.cursor.pos_ns == 2500
    assert len(engine.updates) == 3


def test_slider_page_and_edge_keys_are_direct_seeks(qapp):
    session, engine = make_session()
    view = TraceView(session)
    view.show()
    qapp.processEvents()
    view.focus_slider()
    engine.updates.clear()

    QTest.keyClick(view.slider, Qt.Key.Key_PageDown)
    assert session.controller.cursor.pos_ns == 1400

    QTest.keyClick(view.slider, Qt.Key.Key_Home)
    assert session.controller.cursor.pos_ns == 1000
    QTest.keyClick(view.slider, Qt.Key.Key_End)
    assert session.controller.cursor.pos_ns == 9000
    assert len(engine.updates) == 3


def test_slider_tab_and_waterfall_escape_route_focus(qapp):
    session, _ = make_session()
    view = TraceView(session)
    view.show()
    qapp.processEvents()

    view.focus_slider()
    QTest.keyClick(view.slider, Qt.Key.Key_Tab)
    assert view.waterfall.hasFocus()

    QTest.keyClick(view.waterfall, Qt.Key.Key_Escape)
    assert view.slider.hasFocus()


def test_refresh_replaces_trace_widgets_without_audio_or_stale_signals(qapp):
    session, engine = make_session()
    view = TraceView(session)
    old_waterfall = view.waterfall
    old_slider = view.slider
    engine.updates.clear()
    engine.gestures.clear()
    new_trace = Trace(spans=(
        Span("new-root", None, "new-root", "worker", 10, 20, False, 0),
    ))

    session.replace(new_trace, "New")
    engine.updates.clear()
    engine.gestures.clear()
    view.refresh()

    assert view.waterfall is not old_waterfall
    assert view.slider is not old_slider
    assert view.layout().indexOf(view.slider) >= 0
    assert view.waterfall.accessibleName() == "worker: new-root — 0.00 ms"
    assert session.controller.cursor.pos_ns == 10
    assert engine.updates == []
    assert engine.gestures == []

    assert not isValid(old_waterfall)
    assert isValid(old_slider)
    assert old_slider.parent() is None
    old_slider.fine_step_requested.emit(1)
    assert session.controller.cursor.pos_ns == 10
    assert view.status.text() == "worker: new-root — 0.00 ms"


def test_home_seeks_trace_start_even_when_slider_is_already_zero(qapp):
    trace = Trace(spans=(
        Span("root", None, "root", "api", 0, 10000, False, 0),
        Span("child", "root", "child", "db", 1, 2, False, 1),
    ))
    session, engine = make_session(trace)
    view = TraceView(session)
    QTest.keyClick(view.waterfall, Qt.Key.Key_Right)
    assert session.controller.cursor.pos_ns == 1
    assert view.slider.value() == 0
    engine.updates.clear()
    view.focus_slider()
    QTest.keyClick(view.slider, Qt.Key.Key_Home)
    assert session.controller.cursor.pos_ns == 0
    assert len(engine.updates) == 1
    QTest.keyClick(view.slider, Qt.Key.Key_End)
    assert session.controller.cursor.pos_ns == 10000
    assert len(engine.updates) == 2
    view.deleteLater()


def test_up_down_scrub_same_precise_boundaries_as_right_left(qapp):
    session, engine = make_session()
    view = TraceView(session)
    session.controller.seek(2496)
    view.sync_cursor()
    engine.updates.clear()
    QTest.keyClick(view.slider, Qt.Key.Key_Up)
    assert session.controller.cursor.pos_ns == 2500
    QTest.keyClick(view.slider, Qt.Key.Key_Up)
    assert session.controller.cursor.pos_ns == 2508
    QTest.keyClick(view.slider, Qt.Key.Key_Down)
    assert session.controller.cursor.pos_ns == 2500
    assert len(engine.updates) == 3
    view.deleteLater()


def test_deferred_reveal_is_cancelled_when_view_is_destroyed(qapp, monkeypatch):
    import sys
    from PySide6.QtCore import QCoreApplication, QEvent

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error))
    session, _ = make_session()
    view = TraceView(session)
    view.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(view)
    qapp.processEvents()
    assert errors == []


def test_rapid_replacements_reveal_only_the_current_last_row(qapp):
    session, _ = make_session()
    view = TraceView(session)
    view.resize(500, 300)
    view.show()
    qapp.processEvents()
    for count in (25, 70, 35):
        session.replace(make_long_trace(count), f"Trace {count}")
        view.refresh()
        QTest.keyClick(view.waterfall, Qt.Key.Key_End)
    qapp.processEvents()
    assert session.navigator.focus.span_id == "span-34"
    assert view.scroll_area.verticalScrollBar().value() == (
        view.scroll_area.verticalScrollBar().maximum())
    view.close()
    view.deleteLater()


def test_painter_ends_when_drawing_raises(qapp, monkeypatch):
    import pytest
    from PySide6.QtGui import QImage, QPainter
    from accobs.ui import waterfall as waterfall_mod

    session, _ = make_session()
    view = TraceView(session)
    image = QImage(600, 300, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    monkeypatch.setattr(waterfall_mod, "QPainter", lambda widget: painter)

    def fail_color(service):
        raise RuntimeError("drawing failed")

    monkeypatch.setattr(waterfall_mod, "color_for_service", fail_color)
    try:
        with pytest.raises(RuntimeError, match="drawing failed"):
            view.waterfall.paintEvent(None)
        assert not painter.isActive()
    finally:
        if painter.isActive():
            painter.end()
        view.deleteLater()
