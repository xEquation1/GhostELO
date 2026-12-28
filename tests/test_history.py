import pytest
from hypothesis import given
from hypothesis import strategies as st

from ghostelo.api import Gap, endpoint
from ghostelo.history import History
from ghostelo.ledger import Change, split
from ghostelo.world import T0, World, known_world


def test_assumptions_window_and_prior():
    w = known_world()
    h = History(w.source(), "rapid", T0 + 1000)
    seed = h.seed("ada")
    assert seed.rating == 80 and not seed.assumed
    assert h.seed("ada", 1).rating == 105
    first, second, _ = h.page(seed.root, "2024/01")
    assert h.prior(seed.root, second) == (80, first)
    with pytest.raises(Gap, match="no known"):
        h.prior(seed.root, first)
    h = History(w.source(), "rapid", T0 + 1000, w.initial)
    assert h.seed("ada").assumed
    assert h.prior(seed.root, first) == (100, None)


def test_cross_month_identity_and_gap():
    w = World({"Ada": 300, "Bob": 200})
    w.play("Ada", "Bob", -5, 5)
    w.play("Ada", "Bob", 10, -10, T0 + 70 * 86400)
    h = History(w.source(), "rapid", T0 + 80 * 86400)
    p = h.seed("ada").root
    last = h.page(p, "2024/03")[0]
    w.rows[0]["white"]["username"] = "OldAda"
    h = History(w.source(), "rapid", T0 + 80 * 86400)
    assert h.prior(p, last)[0] == 295
    assert h.notes
    del w.records[endpoint("Ada", "/games/2024/01")]
    with pytest.raises(Gap):
        History(w.source(), "rapid", T0 + 80 * 86400).prior(p, last)


def test_duplicate_rows_and_jumps():
    w = known_world()
    rows = w.records[endpoint("Ada", "/games/2024/01")]["games"]
    rows.append(rows[0])
    h = History(w.source(), "rapid", T0 + 1000, {"Ada": 450})
    p = h.seed("ada").root
    assert len(h.page(p, "2024/01")) == 3
    h.prior(p, h.page(p, "2024/01")[0])
    assert any("Large change" in n for n in h.notes)


@given(
    st.integers(1, 4000),
    st.integers(1, 4000),
    st.integers(1, 4000),
    st.integers(1, 4000),
    st.floats(0, 1),
)
def test_split_conservation(a, b, c, d, q):
    sender, receiver = Change(a, b), Change(c, d)
    x = split(sender, receiver, a * q)
    assert x.sent + x.burned == pytest.approx(q * sender.loss)
    assert x.sent <= receiver.gain + 1e-8
    assert split(sender, receiver, a).sent + x.minted == receiver.gain


def test_utc_spillover_stays_in_source_archive():
    from ghostelo.backward import ancestry
    from ghostelo.forward import trace

    w = World({"Ada": 100, "Bob": 100})
    feb = T0 + 31 * 86400
    w.play("Ada", "Bob", 10, -10, feb + 60)
    w.play("Ada", "Bob", -5, 5, feb + 36000)
    for user in w.initial:
        early = endpoint(user, "/games/2024/01")
        late = endpoint(user, "/games/2024/02")
        w.records[early] = {"games": [w.records[late]["games"].pop(0)]}
        w.records[endpoint(user, "/games/archives")]["archives"].insert(0, early)
    h = History(w.source(), "rapid", feb + 40000, w.initial)
    seed = h.seed("Ada")
    assert seed.month == "2024/01"
    out = trace(h, seed)
    assert len(out.steps) == 2 and out.ratings[seed.root] == 105
    assert ancestry(h, seed).current == 105
    assert h.seed("Ada", 1).rating == 110
