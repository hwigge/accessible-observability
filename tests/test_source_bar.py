from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from accobs.examples import EXAMPLES, load_example
from accobs.ui.source_bar import SourceBar


def test_catalog_ids_are_combo_data_and_load_is_explicit(qapp):
    bar = SourceBar()
    requested = []
    bar.example_requested.connect(requested.append)

    assert bar.example_selector.count() == len(EXAMPLES)
    assert [bar.example_selector.itemData(i) for i in range(bar.example_selector.count())] == [
        example.id for example in EXAMPLES
    ]
    bar.example_selector.setCurrentIndex(1)
    assert requested == []
    QTest.mouseClick(bar.load_example, Qt.MouseButton.LeftButton)
    assert requested == [EXAMPLES[1].id]


def test_set_source_updates_summary_and_story_metadata(qapp):
    bar = SourceBar()

    bar.set_source(load_example("checkout"), "Checkout trace", "checkout")

    assert "Checkout trace" in bar.source_summary.text()
    assert "Checkout trace" in bar.source_summary.accessibleName()
    assert "4 spans" in bar.source_summary.text()
    assert "2 services" in bar.source_summary.text()
    assert "1 error span" in bar.source_summary.text()
    assert bar.example_description.text() == EXAMPLES[0].description
    assert bar.example_description.accessibleName() == EXAMPLES[0].description
    assert bar.example_exercise.text() == EXAMPLES[0].exercise
    assert bar.example_selector.currentData() == "checkout"


def test_set_source_clears_story_for_custom_or_unknown_source(qapp):
    bar = SourceBar()
    trace = load_example("checkout")
    bar.set_source(trace, "Custom trace", None)
    assert bar.example_description.text() == ""
    assert bar.example_exercise.text() == ""
    bar.set_source(trace, "Another trace", "missing")
    assert bar.example_description.text() == ""
    assert bar.example_exercise.text() == ""


def test_open_button_emits_without_loading(qapp):
    bar = SourceBar()
    opened = []
    bar.open_requested.connect(lambda: opened.append(True))
    QTest.mouseClick(bar.open_trace, Qt.MouseButton.LeftButton)
    assert opened == [True]


def test_focus_source_targets_selector(qapp):
    bar = SourceBar()
    bar.show()
    bar.focus_source()
    qapp.processEvents()
    assert bar.example_selector.hasFocus()
