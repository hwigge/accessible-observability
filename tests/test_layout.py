from accobs.trace.model import Span, Trace
from accobs.ui.layout import (GUTTER_PX, PALETTE, color_for_service, layout,
                              time_to_x, tree_order)


def span(sid, parent, start, end, depth=0, error=False):
    return Span(span_id=sid, parent_id=parent, name=sid, service="svc",
                start_ns=start, end_ns=end, error=error, depth=depth)


def make_trace():
    return Trace(spans=(
        span("r", None, 0, 1000),
        span("a", "r", 100, 400, depth=1),
        span("a1", "a", 150, 300, depth=2),
        span("b", "r", 500, 900, depth=1, error=True),
    ))


def test_tree_order_is_dfs():
    assert [s.span_id for s in tree_order(make_trace())] == ["r", "a", "a1", "b"]


def test_time_to_x_maps_bounds():
    t = make_trace()
    assert time_to_x(0, t, 800.0) == 0.0
    assert time_to_x(1000, t, 800.0) == 800.0
    assert time_to_x(500, t, 800.0) == 400.0


def test_layout_rows_geometry_and_min_width():
    t = make_trace()
    rects = {r.span_id: r for r in layout(t, 800.0)}
    assert rects["r"].row == 0 and rects["b"].row == 3
    assert rects["a"].x == 80.0 and rects["a"].w == 240.0
    assert rects["a1"].indent_px == 2 * GUTTER_PX
    assert rects["b"].error is True
    tiny = Trace(spans=(span("r", None, 0, 10**9),
                        span("t", "r", 0, 1, depth=1)))
    tiny_rects = {r.span_id: r for r in layout(tiny, 800.0)}
    assert tiny_rects["t"].w == 2.0                    # px floor


def test_color_stable_and_in_palette():
    assert color_for_service("payments") in PALETTE
    assert color_for_service("payments") == color_for_service("payments")


def test_preorder_handles_chain_beyond_python_recursion_limit():
    from trace_fixtures import deep_trace

    trace = deep_trace(1100)
    assert tree_order(trace) == trace.spans


def test_preorder_preserves_sorted_roots_and_children():
    trace = Trace(spans=(
        span("second-root", None, 50, 100),
        span("late-child", "first-root", 20, 40, 1),
        span("first-root", None, 0, 45),
        span("grandchild", "early-child", 10, 12, 2),
        span("early-child", "first-root", 5, 15, 1),
    ))
    assert [s.span_id for s in tree_order(trace)] == [
        "first-root", "early-child", "grandchild", "late-child", "second-root"]
