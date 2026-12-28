from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ghostelo.api import endpoint
from ghostelo.forward import trace
from ghostelo.history import History
from ghostelo.world import T0, World, known_world


def run(w, eps=0, limit=1000, until=T0 + 10000):
    h = History(w.source(limit), "rapid", until, w.initial)
    return trace(h, h.seed("Ada"), eps), h


def wallets(out):
    return {p.name: v for p, v in out.held.items()}


def test_known_returns_and_burn():
    result, _ = run(known_world())
    assert wallets(result) == pytest.approx({"Ada": 80.6, "Bea": 12, "Cy": 2.4})
    assert result.burned == 5 and result.total == pytest.approx(100)
    assert [x.game.end - T0 for x in result.steps] == [60, 120, 180, 240]


def test_truncated_permanent_and_no_early_crawl():
    result, h = run(known_world(), 4)
    assert wallets(result) == pytest.approx({"Ada": 80, "Bea": 12})
    assert result.unresolved == pytest.approx(3)
    assert result.total == pytest.approx(100)
    assert not any("dee" in url for url in h.source.requests)
    assert not any("cy/games/archives" in url for url in h.source.requests[:3])
    result, _ = run(known_world(), 16)
    assert wallets(result) == {"Ada": 80}
    assert result.unresolved == 15 and result.burned == 5


def test_budget_atomic():
    result, _ = run(known_world(), limit=2)
    assert result.reached == result.seed.after
    assert result.stopped and result.held[result.seed.root] == 100
    result, _ = run(known_world(), limit=4)
    assert result.reached[0] == T0 + 60 and result.stopped
    assert result.total == 100 and wallets(result) == {"Ada": 80, "Bea": 15}


def test_unknown_gain_and_unavailable_holder():
    w = known_world()
    del w.records[endpoint("Bea", "/games/2024/01")]
    result, _ = run(w)
    assert result.unresolved == 20
    w = World({"Ada": 100, "Bea": 100, "Cy": 100})
    w.play("Ada", "Bea", -10, 10)
    w.play("Bea", "Cy", -10, 10, T0 + 40 * 86400)
    w.play("Ada", "Cy", -10, 10, T0 + 50 * 86400)
    del w.records[endpoint("Bea", "/games/2024/02")]
    result, _ = run(w, until=T0 + 60 * 86400)
    assert result.gaps[0][2] == 10 and result.unresolved >= 10
    assert result.total == pytest.approx(100)


def test_two_debits_no_gain_and_tie():
    w = World({"Ada": 100, "Bea": 100})
    w.play("Ada", "Bea", -10, 10, T0)
    w.play("Ada", "Bea", -9, -22, T0)
    x, h = run(w)
    assert x.burned == 11 and x.total == 100 and h.notes


def oracle(w):
    # Independent exact rational vector ledger, no heap, no API and no pruning.
    ratings = w.initial.copy()
    tag = {p: Fraction(100 if p == "Ada" else 0) for p in ratings}
    for row in w.rows:
        sides = {row[c]["username"]: row[c]["rating"] for c in ["white", "black"]}
        for a, b in (list(sides), list(reversed(sides))):
            cost = max(0, ratings[a] - sides[a])
            amount = tag[a] / ratings[a]
            tag[a] -= amount * cost
            tag[b] += amount * min(cost, max(0, sides[b] - ratings[b]))
        ratings.update(sides)
    return tag


games = st.lists(
    st.tuples(st.integers(0, 3), st.integers(1, 3), st.integers(-5, 6), st.integers(-5, 6)),
    max_size=15,
)


@given(games, st.floats(0, 12, allow_nan=False))
@settings(max_examples=120, deadline=None)
def test_heap_matches_rational_oracle_and_truncation(rows, eps):
    names = ["Ada", "Bea", "Cy", "Dee"]
    w = World(dict.fromkeys(names, 100))
    w.play("Ada", "Bea", -10, 10)
    for i, j, a, b in rows:
        w.play(names[i], names[(i + j) % 4], a, b)
    full, _ = run(w)
    cut, _ = run(w, eps)
    exact = oracle(w)
    for name, v in exact.items():
        assert wallets(full).get(name, 0) == pytest.approx(float(v))
        assert wallets(cut).get(name, 0) <= float(v) + 1e-8
    assert full.total == pytest.approx(100)
    assert cut.total == pytest.approx(100)
