from accobs.examples import load_example


def test_n_plus_one_shape():
    t = load_example("n-plus-one")
    db = [s for s in t.spans if s.service == "db"]
    assert len(db) == 20
    assert len({s.name for s in db}) == 1          # identical queries: the smell
    assert all(s.depth == 1 for s in db)


def test_fanout_shape():
    t = load_example("fanout")
    calls = [s for s in t.spans if s.service == "widgets"]
    assert len(calls) == 8
    assert len({s.start_ns for s in calls}) == 1   # truly parallel
    longest = max(calls, key=lambda s: s.end_ns - s.start_ns)
    assert (longest.end_ns - longest.start_ns) > 3 * min(
        s.end_ns - s.start_ns for s in calls)      # audible straggler


def test_error_cascade_shape():
    t = load_example("error-cascade")
    assert all(s.error for s in t.spans)
    assert sorted(s.depth for s in t.spans) == [0, 1, 2, 3]
