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
