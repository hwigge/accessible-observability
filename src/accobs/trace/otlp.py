"""OTLP-JSON (ExportTraceServiceRequest) -> Trace."""
import json
import logging
from pathlib import Path

from accobs.trace.model import Span, Trace

logger = logging.getLogger(__name__)

_STATUS_ERROR = 2


def load_trace(path: str | Path) -> Trace:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("could not load OTLP trace: invalid UTF-8") from exc
    return parse_otlp(json.loads(text))


def parse_otlp(doc: dict) -> Trace:
    _object(doc, "document")
    raw: list[tuple[str, dict]] = []
    for rs_index, rs_value in enumerate(_list(doc, "resourceSpans")):
        rs = _object(rs_value, f"resourceSpans[{rs_index}]")
        resource = rs.get("resource", {})
        service = _service_name(resource)
        for ss_index, ss_value in enumerate(_list(rs, "scopeSpans")):
            ss = _object(ss_value, f"scopeSpans[{ss_index}]")
            for sp_index, sp_value in enumerate(_list(ss, "spans")):
                sp = _object(sp_value, f"spans[{sp_index}]")
                _validate_span(sp)
                raw.append((service, sp))
    if not raw:
        raise ValueError("OTLP document contains no spans")

    span_ids = [sp["spanId"] for _, sp in raw]
    if len(set(span_ids)) != len(span_ids):
        raise ValueError("OTLP document contains duplicate spanId")

    parents: dict[str, str | None] = {
        sp["spanId"]: sp.get("parentSpanId") or None for _, sp in raw
    }
    spans: list[Span] = []
    for service, sp in raw:
        start = int(sp["startTimeUnixNano"])
        end = int(sp["endTimeUnixNano"])
        if end <= start:
            end = start + 1
        spans.append(Span(
            span_id=sp["spanId"],
            parent_id=sp.get("parentSpanId") or None,
            name=sp.get("name", ""),
            service=service,
            start_ns=start,
            end_ns=end,
            error=sp.get("status", {}).get("code") == _STATUS_ERROR,
            depth=_depth(sp["spanId"], parents),
        ))
    trace = Trace(spans=tuple(spans))
    if not trace.roots():
        # Every span's parent is also in the document, so the parent links
        # form a cycle. `_depth` tolerates that, but the trace has no span to
        # start navigating from. Raising here keeps the CLI's error path.
        raise ValueError(
            "OTLP document has no root span: every parentSpanId resolves "
            "inside the document (cyclic parent links)")
    logger.info("parsed %d spans", len(spans))
    return trace


def _service_name(resource: dict) -> str:
    resource = _object(resource, "resource")
    for index, attr_value in enumerate(_list(resource, "attributes")):
        attr = _object(attr_value, f"resource.attributes[{index}]")
        if "key" not in attr or not isinstance(attr["key"], str):
            raise ValueError("OTLP resource attribute key must be a string")
        if "value" not in attr or not isinstance(attr["value"], dict):
            raise ValueError("OTLP resource attribute value must be an object")
        if attr["key"] == "service.name":
            value = attr["value"]
            service = value.get("stringValue")
            if not isinstance(service, str):
                raise ValueError("OTLP resource service.name must be a string")
            return service
    return "unknown"


def _object(value: object, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"OTLP {field} must be an object")
    return value


def _list(parent: dict, field: str) -> list:
    value = parent.get(field, [])
    if not isinstance(value, list):
        prefix = "resource " if field == "attributes" else ""
        raise ValueError(f"OTLP {prefix}{field} must be a list")
    return value


def _validate_span(span: dict) -> None:
    for field in ("traceId", "spanId", "startTimeUnixNano", "endTimeUnixNano"):
        if field not in span:
            raise ValueError(f"OTLP span is missing {field}")

    for field in ("traceId", "spanId"):
        if not isinstance(span[field], str):
            raise ValueError(f"OTLP span {field} must be a string")

    parent = span.get("parentSpanId")
    if parent is not None and not isinstance(parent, str):
        raise ValueError("OTLP span parentSpanId must be a string")

    for field in ("startTimeUnixNano", "endTimeUnixNano"):
        value = span[field]
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError(f"OTLP span {field} must be an integer")
        try:
            int(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"OTLP span {field} must be an integer") from exc

    if "name" in span and not isinstance(span["name"], str):
        raise ValueError("OTLP span name must be a string")

    status = span.get("status", {})
    if not isinstance(status, dict):
        raise ValueError("OTLP span status must be an object")
    if "code" in status and (
        isinstance(status["code"], bool) or not isinstance(status["code"], int)
    ):
        raise ValueError("OTLP span status code must be an integer")


def _depth(span_id: str, parents: dict[str, str | None]) -> int:
    depth = 0
    seen = {span_id}
    current = parents.get(span_id)
    while current is not None and current in parents and current not in seen:
        seen.add(current)
        depth += 1
        current = parents.get(current)
    if current is not None and current not in parents:
        depth += 1  # parent exists but is not in this doc (partial trace)
    return depth
