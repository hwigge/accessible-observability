from accobs.scrub.cursor import Cursor


def test_starts_at_start_and_moves_both_directions():
    c = Cursor(start_ns=100, end_ns=200)
    assert c.pos_ns == 100
    c.move(30)
    assert c.pos_ns == 130
    c.move(-20)
    assert c.pos_ns == 110


def test_move_clamps_and_reports_edge():
    c = Cursor(start_ns=100, end_ns=200)
    assert c.move(500) is True
    assert c.pos_ns == 200
    assert c.move(-500) is True
    assert c.pos_ns == 100
    assert c.move(10) is False


def test_seek_clamps():
    c = Cursor(start_ns=100, end_ns=200)
    c.seek(150)
    assert c.pos_ns == 150
    c.seek(999)
    assert c.pos_ns == 200
    c.seek(0)
    assert c.pos_ns == 100
