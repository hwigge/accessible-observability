"""Waterfall widget: thin Qt shell over pure layout + navigator."""
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QKeyEvent, QMouseEvent, QPainter,
                           QPalette, QPen)
from PySide6.QtWidgets import QWidget

from accobs.scrub.controller import Controller
from accobs.scrub.navigator import Bump, Navigator
from accobs.trace.model import Span, Trace
from accobs.ui.layout import (GUTTER_PX, ROW_H, color_for_service, layout,
                              time_to_x, tree_order)

logger = logging.getLogger(__name__)

_ERROR_EDGE = QColor(220, 30, 30)
# Ring and playhead are derived from the palette so they invert with the
# system theme: hardcoded light-on-dark is invisible on a light theme, which
# is exactly what low-vision users often run.
_PLAYHEAD_ALPHA = 160


class Waterfall(QWidget):
    focus_changed = Signal(object)
    bumped = Signal(str)

    def __init__(self, trace: Trace, navigator: Navigator,
                 controller: Controller, on_escape) -> None:
        super().__init__()
        self._trace = trace
        self._nav = navigator
        self._controller = controller
        self._on_escape = on_escape
        self._max_depth = max(s.depth for s in trace.spans)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Trace waterfall")
        self.setAccessibleDescription(
            "Arrow keys move between siblings and levels; Tab and Shift+Tab "
            "step forward and back through time; E jumps to the next error; "
            "Home and End go to the first and last span; Escape returns to "
            "the time slider")

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: A002 - Qt API
        return False

    @property
    def _gutter(self) -> float:
        # Preserve shallow indentation, reserving most of the width for time.
        return min(self._max_depth * GUTTER_PX + 40, self.width() * 0.25)

    def time_x(self, time_ns: int) -> float:
        return self._gutter + time_to_x(time_ns, self._trace, self._plot_width())

    def _plot_width(self) -> float:
        return max(float(self.width() - self._gutter), 1.0)

    def _focus_ring_color(self) -> QColor:
        return self.palette().color(QPalette.ColorRole.WindowText)

    def _playhead_color(self) -> QColor:
        color = QColor(self.palette().color(QPalette.ColorRole.WindowText))
        color.setAlpha(_PLAYHEAD_ALPHA)
        return color

    def _apply(self, result: Span | Bump) -> None:
        """Single path for every focus attempt — keyboard and mouse alike.

        A refused move must be perceivable: it ticks through the audio engine
        we own and reports its reason so the window can put it on the status
        line.
        """
        if isinstance(result, Bump):
            self._controller.bump()
            logger.debug("bump: %s", result.reason)
            self.bumped.emit(result.reason)
        else:
            self._controller.focus(result)
            self.focus_changed.emit(self._nav.focus)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        # Most xkb layouts send ISO_Left_Tab (Qt::Key_Backtab) for Shift+Tab,
        # but a plain Key_Tab carrying ShiftModifier must not move forward.
        if (key == Qt.Key.Key_Tab
                and event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            key = Qt.Key.Key_Backtab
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
            self._apply(self._nav.focus_on(order[row]))
        else:
            self._apply(Bump("no-span-here"))

    def paintEvent(self, event) -> None:
        indent_step = ((self._gutter - 40) / self._max_depth
                       if self._max_depth else GUTTER_PX)
        rects = layout(self._trace, self._plot_width(), max(0.0, indent_step))
        playhead_x = int(self.time_x(self._controller.cursor.pos_ns))
        painter = QPainter(self)
        try:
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
                    painter.setPen(QPen(self._focus_ring_color(), 3))
                    painter.drawRect(int(self._gutter + r.x) - 2, y - 2,
                                     max(int(r.w), 2) + 4, ROW_H - 2)
            painter.setPen(QPen(self._playhead_color(), 1, Qt.PenStyle.DashLine))
            painter.drawLine(playhead_x, 0, playhead_x, len(rects) * ROW_H)
        finally:
            painter.end()

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(400, len(self._trace.spans) * ROW_H)
