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
