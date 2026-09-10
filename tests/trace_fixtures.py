"""Small generated traces for traversal and rendering regressions."""
from accobs.trace.model import Span, Trace


def deep_trace(count):
    return Trace(spans=tuple(
        Span(str(i), str(i - 1) if i else None, f"span-{i}", "worker",
             i, count * 2 - i, False, i)
        for i in range(count)))
