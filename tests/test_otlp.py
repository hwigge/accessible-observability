from pathlib import Path

import pytest

from accobs.trace.otlp import load_trace, parse_otlp

FIXTURE = Path(__file__).parent / "fixtures" / "checkout.json"


def test_load_trace_parses_all_spans_with_services():
    trace = load_trace(FIXTURE)
    by_id = {s.span_id: s for s in trace.spans}
    assert set(by_id) == {"s1", "s2", "s3", "s4"}
    assert by_id["s1"].service == "frontend"
    assert by_id["s3"].service == "payments"
    assert by_id["s1"].start_ns == 1000          # string nano parsed
    assert by_id["s3"].start_ns == 2000          # int nano parsed


def test_depth_follows_parent_chain():
    by_id = {s.span_id: s for s in load_trace(FIXTURE).spans}
    assert by_id["s1"].depth == 0
    assert by_id["s2"].depth == 1
    assert by_id["s3"].depth == 1
    assert by_id["s4"].depth == 2


def test_error_status_and_zero_length_span():
    by_id = {s.span_id: s for s in load_trace(FIXTURE).spans}
    assert by_id["s3"].error is True
    assert by_id["s2"].error is False
    assert by_id["s4"].end_ns == by_id["s4"].start_ns + 1


def test_empty_document_raises():
    with pytest.raises(ValueError):
        parse_otlp({"resourceSpans": []})


def _doc(*spans: dict) -> dict:
    return {
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
            "scopeSpans": [{"spans": list(spans)}]
        }]
    }


_CYCLE_SPANS = (
    {"traceId": "t1", "spanId": "s1", "parentSpanId": "s2",
     "startTimeUnixNano": 100, "endTimeUnixNano": 200, "status": {}},
    {"traceId": "t1", "spanId": "s2", "parentSpanId": "s1",
     "startTimeUnixNano": 150, "endTimeUnixNano": 250, "status": {}},
)


def test_cycle_safety_terminates():
    """Cycle in parentSpanId chain (s1→s2→s1) does not hang."""
    root = {"traceId": "t1", "spanId": "r", "startTimeUnixNano": 50,
            "endTimeUnixNano": 300, "status": {}}
    trace = parse_otlp(_doc(root, *_CYCLE_SPANS))
    by_id = {s.span_id: s for s in trace.spans}
    assert len(by_id) == 3
    # Both cycle spans have a parent in doc; seen set prevents revisiting.
    assert by_id["s1"].depth == 1
    assert by_id["s2"].depth == 1


def test_rootless_trace_raises_instead_of_crashing_the_window():
    """Every parentSpanId resolves in-doc, so `roots()` is empty. Raising here
    keeps the CLI's error path; otherwise Navigator's `roots()[0]` raises
    IndexError at window construction, outside the CLI's try/except."""
    with pytest.raises(ValueError, match="no root span"):
        parse_otlp(_doc(*_CYCLE_SPANS))


def test_partial_trace_unknown_parent_adds_one():
    """Parent exists but is absent from document: depth += 1 for missing root."""
    doc = {
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
            "scopeSpans": [{"spans": [
                {"traceId": "t1", "spanId": "s1", "parentSpanId": "unknown",
                 "startTimeUnixNano": 100, "endTimeUnixNano": 200, "status": {}},
            ]}]
        }]
    }
    trace = parse_otlp(doc)
    by_id = {s.span_id: s for s in trace.spans}
    # s1 has no hops within the doc (parent not in doc), but parent exists
    # so _depth finds current != None and current not in parents, adds 1
    assert by_id["s1"].depth == 1


def test_empty_string_parent_treated_as_root():
    """Empty-string parentSpanId is normalized to None (root span)."""
    doc = {
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
            "scopeSpans": [{"spans": [
                {"traceId": "t1", "spanId": "s1", "parentSpanId": "",
                 "startTimeUnixNano": 100, "endTimeUnixNano": 200, "status": {}},
            ]}]
        }]
    }
    trace = parse_otlp(doc)
    by_id = {s.span_id: s for s in trace.spans}
    # Empty string should be normalized to None via "or None"
    assert by_id["s1"].parent_id is None
    assert by_id["s1"].depth == 0
