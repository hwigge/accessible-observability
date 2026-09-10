from dataclasses import FrozenInstanceError

import pytest

from accobs.examples import EXAMPLES, Example, load_example


EXPECTED_IDS = ("checkout", "n-plus-one", "fanout", "error-cascade")


def test_catalog_has_stable_order_and_metadata():
    assert isinstance(EXAMPLES, tuple)
    assert tuple(example.id for example in EXAMPLES) == EXPECTED_IDS
    assert all(isinstance(example, Example) for example in EXAMPLES)
    assert all(example.title for example in EXAMPLES)
    assert all(example.description for example in EXAMPLES)
    assert all(example.exercise for example in EXAMPLES)


def test_example_metadata_is_frozen():
    with pytest.raises(FrozenInstanceError):
        EXAMPLES[0].title = "Changed"


@pytest.mark.parametrize("example_id", EXPECTED_IDS)
def test_load_example_returns_each_trace(example_id):
    trace = load_example(example_id)
    assert trace.spans
    assert all(span.span_id for span in trace.spans)


def test_load_example_rejects_unknown_id():
    with pytest.raises(ValueError, match="unknown example"):
        load_example("missing")


def test_load_example_does_not_depend_on_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert load_example("checkout").spans
