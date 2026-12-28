from math import prod

import pytest

from ghostelo.analysis import forecast, half_life, retention, study
from ghostelo.backward import ancestry
from ghostelo.forward import trace
from ghostelo.history import History
from ghostelo.snapshot import CUTOFF, USER, WINDOW, sample
from ghostelo.world import T0, World, known_world


def fixture(limit):
    h = History(sample(limit), "rapid", CUTOFF)
    return h, h.seed(USER, WINDOW)


def test_saved_public_window_and_cold_budgets():
    h, s = fixture(100)
    f = trace(h, s, 1)
    b = ancestry(h, s, 0)
    assert not f.stopped and not b.stopped and not h.notes
    assert len(f.steps) == 67 and len(retention(f)) == 11
    assert f.seed.rating == 852 and f.ratings[s.root] == 833 == b.current
    assert f.held[s.root] == pytest.approx(802.8709104531903)
    assert f.unresolved == pytest.approx(1.69803488808656)
    assert sum(p.amount for p in b.direct if p.kind == "Opponent") == pytest.approx(
        833 - f.held[s.root]
    )
    assert f.requests == 33 and b.requests == 37
    rows = study(fixture, [1, 10], [1, 8, 40])
    assert rows[0].result is None and rows[1].error
    assert rows[2].result.held == f.held and not rows[4].error
    assert rows[5].result.unresolved > rows[2].result.unresolved


def test_survival_excludes_roundtrip():
    w = known_world()
    h = History(w.source(), "rapid", T0 + 1000, w.initial)
    pts = retention(trace(h, h.seed("Ada")))
    assert pts[-1].home == pytest.approx(80.6)
    assert pts[-1].pro == pytest.approx(100 * prod(p.factor for p in pts))
    assert pts[-1].pro == 80
    assert half_life(pts).observed is None
    a = forecast(pts, 30, 100, 7)
    assert a == forecast(pts, 30, 100, 7)
    assert a.low[0] == a.high[0] == 80
    assert all(lo <= med <= hi <= 80 for lo, med, hi in zip(a.low, a.median, a.high, strict=True))


def test_policy_order_and_half_life():
    w = World({"Ada": 100, "Bea": 150})
    w.play("Ada", "Bea", 50, -50)
    w.play("Ada", "Bea", -75, 75)
    h = History(w.source(), "rapid", T0 + 1000, w.initial)
    pts = retention(trace(h, h.seed("Ada")))
    p = pts[-1]
    assert (p.fifo, p.pro, p.lifo) == (25, 50, 75)
    assert half_life(pts).observed == half_life(pts).geometric == 2
    assert half_life(pts[:2]).geometric is None
    with pytest.raises(ValueError):
        forecast(pts[:1])
