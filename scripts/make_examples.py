"""Regenerate the bundled story traces. Deterministic - no randomness."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "examples"


def span(sid, parent, name, start_ms, dur_ms, error=False):
    ns = lambda ms: str(int(ms * 1_000_000))  # noqa: E731 - tiny local helper
    s = {"traceId": "t", "spanId": sid, "name": name,
         "startTimeUnixNano": ns(start_ms),
         "endTimeUnixNano": ns(start_ms + dur_ms),
         "status": {"code": 2 if error else 1}}
    if parent:
        s["parentSpanId"] = parent
    return s


def resource_spans(service, spans):
    return {"resource": {"attributes": [
                {"key": "service.name", "value": {"stringValue": service}}]},
            "scopeSpans": [{"spans": spans}]}


def write(name, *groups):
    doc = {"resourceSpans": list(groups)}
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {path}")


def n_plus_one():
    api = [span("root", None, "GET /orders", 0, 450)]
    db = [span(f"q{i}", "root", "SELECT order_line", 20 + i * 20, 14)
          for i in range(20)]
    write("n-plus-one", resource_spans("api", api), resource_spans("db", db))


def fanout():
    api = [span("root", None, "GET /dashboard", 0, 320)]
    downstream = [span(f"call{i}", "root", f"GET /widget/{i}", 10, 80)
                  for i in range(7)]
    downstream.append(span("call7", "root", "GET /widget/7", 10, 290))  # straggler
    write("fanout", resource_spans("api", api),
          resource_spans("widgets", downstream))


def error_cascade():
    write("error-cascade",
          resource_spans("gateway", [span("g", None, "POST /pay", 0, 1200,
                                          error=True)]),
          resource_spans("orders", [span("o", "g", "create-order", 50, 1100,
                                         error=True)]),
          resource_spans("payments", [span("p", "o", "charge", 100, 1000,
                                           error=True)]),
          resource_spans("bank-adapter", [span("b", "p", "bank-call", 150, 900,
                                               error=True)]))


if __name__ == "__main__":
    n_plus_one()
    fanout()
    error_cascade()
