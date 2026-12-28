import asyncio
import json

import pytest

from docs import core
from web.example import preview


def test_web_snapshot_matches_python():
    result = asyncio.run(preview())
    assert result["held"][0][1] == pytest.approx(802.87091045319)
    assert len(result["log"]) == 67
    assert result["lost"] == pytest.approx(1.69803488808656)
    assert result["back"]["current"] == 833


def test_browser_recursive_and_simulation():
    core.status = lambda _: None
    cfg = dict(synthetic=True, limit=40, extra=20, epsilon=0, branches=20, kind="trace")
    result = json.loads(asyncio.run(core.execute(json.dumps(cfg))))
    assert result["back"]["expanded"] == 4
    assert sum(
        p["value"]
        for p in result["back"]["origins"]
        if p["owner"] == "Ada" and p["kind"] == "Starting"
    ) == pytest.approx(80.6)
    assert result["held"][0][1] == pytest.approx(80.6)
    trial = asyncio.run(core.compare([(4, 20)]))
    assert trial[0]["lost"] == pytest.approx(3)
    assert core.forecast(core.points).median[0] == pytest.approx(80)


def test_full_timeline_survives_network_exhaustion():
    source = core.known_world().source()

    async def read(url, left, *_):
        if not left:
            return json.dumps({"stop": "Request budget reached", "cost": 0})
        return json.dumps({"body": source.get(url), "cost": 1})

    core.read_page = read
    core.status = lambda _: None
    cfg = dict(
        user="Ada",
        pool="rapid",
        recent=None,
        until=core.T0 + 240,
        assumptions={},
        limit=2,
        extra=0,
        branches=5,
        epsilon=1,
    )
    # Start before a known debit to force a counterparty lookup.
    cfg["assumptions"] = {"Ada": 100}
    result = asyncio.run(core.analyze(cfg))
    assert result["stopped"] and not result["log"]
    assert len(result["personal"]) == 3
    assert result["curve"][-1] == [110, 80, 80, 80, None]
    assert result["back"]["current"] == 110
    assert sum(p["value"] for p in result["back"]["origins"]) == pytest.approx(110)
