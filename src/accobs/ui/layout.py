"""Pure waterfall geometry. No Qt imports — unit-testable headless."""
import zlib
from dataclasses import dataclass

from accobs.trace.model import Span, Trace

ROW_H = 22
GUTTER_PX = 14
MIN_BAR_W = 2.0

PALETTE: tuple[tuple[int, int, int], ...] = (
    (0, 114, 178), (230, 159, 0), (0, 158, 115), (204, 121, 167),
    (86, 180, 233), (240, 228, 66), (213, 94, 0), (153, 153, 153))


@dataclass(frozen=True, slots=True)
class SpanRect:
    span_id: str
    row: int
    x: float
    w: float
    indent_px: float
    error: bool


def tree_order(trace: Trace) -> tuple[Span, ...]:
    order: list[Span] = []

    def visit(span: Span) -> None:
        order.append(span)
        for child in trace.children_of(span.span_id):
            visit(child)

    for root in trace.roots():
        visit(root)
    return tuple(order)


def time_to_x(t_ns: int, trace: Trace, width_px: float) -> float:
    total = trace.end_ns - trace.start_ns
    if total <= 0:
        return 0.0
    return (t_ns - trace.start_ns) / total * width_px


def layout(trace: Trace, width_px: float) -> tuple[SpanRect, ...]:
    rects = []
    for row, span in enumerate(tree_order(trace)):
        x = time_to_x(span.start_ns, trace, width_px)
        w = max(time_to_x(span.end_ns, trace, width_px) - x, MIN_BAR_W)
        rects.append(SpanRect(span_id=span.span_id, row=row, x=x, w=w,
                              indent_px=span.depth * GUTTER_PX,
                              error=span.error))
    return tuple(rects)


def color_for_service(service: str) -> tuple[int, int, int]:
    return PALETTE[zlib.crc32(service.encode("utf-8")) % len(PALETTE)]
