"""Bundled trace examples and their listening guidance."""

from dataclasses import dataclass
import importlib.resources
import json

from accobs.trace.model import Trace
from accobs.trace.otlp import parse_otlp


@dataclass(frozen=True, slots=True)
class Example:
    """A bundled trace and the guidance shown alongside it."""

    id: str
    title: str
    description: str
    exercise: str


EXAMPLES: tuple[Example, ...] = (
    Example(
        id="checkout",
        title="Checkout",
        description="A checkout request with a single declined payment error.",
        exercise="Explore Checkout's single error and follow it through the payment span.",
    ),
    Example(
        id="n-plus-one",
        title="N+1 queries",
        description="Twenty repeated database queries run one after another.",
        exercise="Tab through the repeated queries and hear the N+1 pattern.",
    ),
    Example(
        id="fanout",
        title="Parallel fanout",
        description="Eight widget calls start together, with one slower straggler.",
        exercise="Compare fanout call durations and scrub through the shared end.",
    ),
    Example(
        id="error-cascade",
        title="Error cascade",
        description="A payment failure propagates through four services.",
        exercise="Press E through the error cascade and follow each failing span.",
    ),
)

_BY_ID = {example.id: example for example in EXAMPLES}


def load_example(example_id: str) -> Trace:
    """Load a bundled example by stable catalog ID."""
    if example_id not in _BY_ID:
        raise ValueError(f"unknown example: {example_id}")
    resource = importlib.resources.files("accobs.examples").joinpath(
        f"{example_id}.json"
    )
    document = json.loads(resource.read_text(encoding="utf-8"))
    return parse_otlp(document)
