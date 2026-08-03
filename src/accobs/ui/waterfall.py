"""Waterfall widget: thin Qt shell over pure layout + navigator."""
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QKeyEvent, QMouseEvent, QPainter,
                           QPen)
from PySide6.QtWidgets import QApplication, QWidget

from accobs.scrub.controller import Controller
from accobs.scrub.navigator import Bump, Navigator
from accobs.trace.model import Span, Trace
from accobs.ui.layout import (GUTTER_PX, ROW_H, color_for_service, layout,
                              time_to_x, tree_order)

logger = logging.getLogger(__name__)

_FOCUS_RING = QColor(255, 255, 255)
_ERROR_EDGE = QColor(220, 30, 30)
_PLAYHEAD = QColor(200, 200, 200)


class Waterfall(QWidget):
    focus_changed = Signal(object)

    def __init__(self, trace: Trace, navigator: Navigator,
                 controller: Controller, on_escape) -> None:
        super().__init__()
        self._trace = trace
        self._nav = navigator
        self._controller = controller
        self._on_escape = on_escape
        self._gutter = max(s.depth for s in trace.spans) * GUTTER_PX + 40
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Trace waterfall")
        self.setAccessibleDescription(
            "Arrow keys move between siblings and levels; Tab steps through "
            "time; E jumps to the next error; Home and End go to the first "
            "and last span; Escape returns to the time slider")

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: A002 - Qt API
        return False

    def _plot_width(self) -> float:
        return max(float(self.width() - self._gutter), 1.0)

    def _apply(self, result: Span | Bump) -> None:
        if isinstance(result, Bump):
            QApplication.beep()
            logger.debug("bump: %s", result.reason)
        else:
            self._controller.focus(result)
        self.focus_changed.emit(self._nav.focus)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        nav = self._nav
        moves = {
            Qt.Key.Key_Up: nav.prev_sibling,
            Qt.Key.Key_Down: nav.next_sibling,
            Qt.Key.Key_Right: nav.first_child,
            Qt.Key.Key_Left: nav.parent,
            Qt.Key.Key_Tab: nav.next_chronological,
            Qt.Key.Key_Backtab: nav.prev_chronological,
            Qt.Key.Key_E: nav.next_error,
            Qt.Key.Key_Home: nav.home,
            Qt.Key.Key_End: nav.end,
        }
        if key == Qt.Key.Key_Escape:
            self._on_escape()
        elif key in moves:
            self._apply(moves[key]())
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        row = int(event.position().y() // ROW_H)
        order = tree_order(self._trace)
        if 0 <= row < len(order):
            span = order[row]
            self._nav_focus_to(span)

    def _nav_focus_to(self, span: Span) -> None:
        self._nav.focus_on(span)
        self._controller.focus(span)
        self.focus_changed.emit(span)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rects = layout(self._trace, self._plot_width())
        for r in rects:
            span = self._trace.span(r.span_id)
            y = r.row * ROW_H + 3
            color = QColor(*color_for_service(span.service))
            painter.fillRect(int(self._gutter + r.x), y, max(int(r.w), 2),
                             ROW_H - 6, color)
            if r.error:
                painter.setPen(QPen(_ERROR_EDGE, 2))
                painter.setBrush(QBrush(_ERROR_EDGE,
                                        Qt.BrushStyle.BDiagPattern))
                painter.drawRect(int(self._gutter + r.x), y,
                                 max(int(r.w), 2), ROW_H - 6)
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.fillRect(int(r.indent_px), y + ROW_H // 3, 8, 4, color)
            if span.span_id == self._nav.focus.span_id:
                painter.setPen(QPen(_FOCUS_RING, 3))
                painter.drawRect(int(self._gutter + r.x) - 2, y - 2,
                                 max(int(r.w), 2) + 4, ROW_H - 2)
        painter.setPen(QPen(_PLAYHEAD, 1, Qt.PenStyle.DashLine))
        x = int(self._gutter + time_to_x(self._controller.cursor.pos_ns,
                                         self._trace, self._plot_width()))
        painter.drawLine(x, 0, x, len(rects) * ROW_H)
        painter.end()

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(400, len(self._trace.spans) * ROW_H)
