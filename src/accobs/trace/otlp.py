"""OTLP-JSON (ExportTraceServiceRequest) -> Trace."""
import json
import logging
from pathlib import Path

from accobs.trace.model import Span, Trace

logger = logging.getLogger(__name__)

_STATUS_ERROR = 2


def load_trace(path: str | Path) -> Trace:
    text = Path(path).read_text(encoding="utf-8")
    return parse_otlp(json.loads(text))


def parse_otlp(doc: dict) -> Trace:
    raw: list[tuple[str, dict]] = []
    for rs in doc.get("resourceSpans", []):
        service = _service_name(rs.get("resource", {}))
        for ss in rs.get("scopeSpans", []):
            for sp in ss.get("spans", []):
                raw.append((service, sp))
    if not raw:
        raise ValueError("OTLP document contains no spans")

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
    for attr in resource.get("attributes", []):
        if attr.get("key") == "service.name":
            return attr.get("value", {}).get("stringValue", "unknown")
    return "unknown"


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
