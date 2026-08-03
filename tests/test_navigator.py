from accobs.scrub.navigator import Bump, Navigator
from accobs.trace.model import Span, Trace


def span(sid, parent, start, end, error=False):
    return Span(span_id=sid, parent_id=parent, name=f"op-{sid}", service="svc",
                start_ns=start, end_ns=end, error=error, depth=0)


def make_trace():
    return Trace(spans=(
        span("r", None, 0, 100),
        span("a", "r", 10, 40),
        span("b", "r", 20, 90, error=True),
        span("a1", "a", 15, 30),
    ))


def test_initial_focus_and_tree_moves():
    nav = Navigator(make_trace())
    assert nav.focus.span_id == "r"
    assert nav.first_child().span_id == "a"
    assert nav.next_sibling().span_id == "b"
    assert nav.prev_sibling().span_id == "a"
    assert nav.first_child().span_id == "a1"
    assert nav.parent().span_id == "a"
    assert nav.parent().span_id == "r"


def test_bumps_do_not_move_focus():
    nav = Navigator(make_trace())
    result = nav.parent()
    assert isinstance(result, Bump)
    assert nav.focus.span_id == "r"
    nav.first_child()                      # at "a"
    assert isinstance(nav.prev_sibling(), Bump)
    assert nav.focus.span_id == "a"


def test_chronological_and_home_end():
    nav = Navigator(make_trace())
    assert nav.next_chronological().span_id == "a"
    assert nav.next_chronological().span_id == "a1"
    assert nav.prev_chronological().span_id == "a"
    assert nav.end().span_id == "b"
    assert isinstance(nav.next_chronological(), Bump)
    assert nav.home().span_id == "r"
    assert isinstance(nav.prev_chronological(), Bump)


def test_next_error_wraps_and_bumps_when_none():
    nav = Navigator(make_trace())
    assert nav.next_error().span_id == "b"
    assert nav.next_error().span_id == "b"   # wraps back around to itself
    clean = Trace(spans=(span("r", None, 0, 10),))
    assert isinstance(Navigator(clean).next_error(), Bump)


def test_focus_on_sets_focus_directly():
    t = make_trace()
    nav = Navigator(t)
    nav.focus_on(t.span("a1"))
    assert nav.focus.span_id == "a1"
