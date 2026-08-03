import pytest

from accobs.trace.model import Span, Trace


def make_span(span_id="a", parent=None, start=0, end=100, depth=0,
              service="svc", error=False):
    return Span(span_id=span_id, parent_id=parent, name=f"op-{span_id}",
                service=service, start_ns=start, end_ns=end,
                error=error, depth=depth)


def test_trace_bounds_span_all_spans():
    t = Trace(spans=(make_span("a", start=50, end=200),
                     make_span("b", start=10, end=120)))
    assert t.start_ns == 10
    assert t.end_ns == 200


def test_spans_at_returns_only_active_spans():
    t = Trace(spans=(make_span("a", start=0, end=100),
                     make_span("b", start=50, end=150)))
    assert [s.span_id for s in t.spans_at(25)] == ["a"]
    assert {s.span_id for s in t.spans_at(75)} == {"a", "b"}
    assert t.spans_at(200) == ()


def test_spans_at_start_inclusive_end_exclusive():
    t = Trace(spans=(make_span("a", start=10, end=20),))
    assert t.spans_at(10) != ()
    assert t.spans_at(20) == ()


def make_tree_trace():
    return Trace(spans=(
        make_span("root", start=0, end=100),
        Span(span_id="a", parent_id="root", name="op-a", service="svc",
             start_ns=10, end_ns=40, error=False, depth=1),
        Span(span_id="b", parent_id="root", name="op-b", service="svc",
             start_ns=20, end_ns=90, error=True, depth=1),
        Span(span_id="a1", parent_id="a", name="op-a1", service="svc",
             start_ns=15, end_ns=30, error=False, depth=2),
        Span(span_id="orphan", parent_id="ghost", name="op-o", service="svc",
             start_ns=5, end_ns=8, error=False, depth=1),
    ))


def test_roots_include_orphans_sorted_by_start():
    t = make_tree_trace()
    assert [s.span_id for s in t.roots()] == ["root", "orphan"]


def test_children_sorted_and_empty_for_leaf():
    t = make_tree_trace()
    assert [s.span_id for s in t.children_of("root")] == ["a", "b"]
    assert t.children_of("a1") == ()


def test_chronological_order_and_span_lookup():
    t = make_tree_trace()
    assert [s.span_id for s in t.chronological()] == ["root", "orphan", "a", "a1", "b"]
    assert t.span("b").error is True
    with pytest.raises(KeyError):
        t.span("nope")
