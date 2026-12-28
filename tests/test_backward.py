import math
from itertools import pairwise

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ghostelo.backward import ancestry
from ghostelo.forward import trace
from ghostelo.history import History
from ghostelo.world import T0, World, known_world


def amount(parts, kind, name=None):
    return math.fsum(
        p.amount for p in parts if p.kind == kind and (not name or p.owner.name == name)
    )


def solve(w, n=20, budget=100, assume=True):
    h = History(w.source(budget), "rapid", T0 + 10000, w.initial if assume else {})
    return ancestry(h, h.seed("Ada"), n)


def test_returned_and_minted():
    x = solve(known_world())
    assert x.current == 110
    assert amount(x.direct, "Starting") == 80
    assert amount(x.direct, "Opponent", "Cy") == 25
    assert amount(x.direct, "Opponent", "Dee") == 3
    assert amount(x.direct, "Minted") == 2
    assert amount(x.origins, "Starting", "Ada") == pytest.approx(80.6)
    assert amount(x.origins, "Minted") == pytest.approx(2.4)
    assert amount(x.origins, "Unexplored") == 0
    assert [p.owner.name for p in x.expanded] == ["Cy", "Bea", "Dee", "Ada"]


def test_unsearched_not_minted():
    x = solve(known_world(), 0)
    assert amount(x.origins, "Unexplored") == 28
    assert amount(x.direct, "Minted") == 2
    x = solve(known_world(), budget=2)
    assert x.stopped
    assert amount(x.origins, "Unexplored") == 30 and amount(x.origins, "Minted") == 0
    x = solve(known_world(), assume=False)
    assert amount(x.origins, "Unexplored") > 0
    assert amount(x.direct, "Starting") == 80


def test_post_window_and_cycles():
    w = known_world()
    h = History(w.source(), "rapid", T0 + 10000, w.initial)
    x = ancestry(h, h.seed("Ada", 1))
    assert amount(x.direct, "Starting") == 105 and x.current == 110
    assert all(all(a.key > b.key for a, b in pairwise(p.path)) for p in x.origins)


@given(st.lists(st.tuples(st.integers(-8, 8), st.integers(-8, 8)), min_size=1, max_size=12))
@settings(deadline=None)
def test_duality(pairs):
    w = World({"Ada": 100, "Bea": 100})
    for a, b in pairs:
        w.play("Ada", "Bea", a, b)
    x = solve(w, n=10000)
    h = History(w.source(), "rapid", T0 + 10000, w.initial)
    f = trace(h, h.seed("Ada"), 0)
    assert amount(x.origins, "Starting", "Ada") == pytest.approx(f.held[f.seed.root])
    assert amount(x.origins, "Unexplored") == 0
