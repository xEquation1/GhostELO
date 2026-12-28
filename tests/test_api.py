import httpx
import pytest

from ghostelo.api import Client, Exhausted, Gap, endpoint
from ghostelo.model import comparison, parse

URL = endpoint("Example", "/games/archives")


def mock(tmp_path, handler, **kw):
    return Client(
        tmp_path / "test.sqlite",
        "admin@example.org",
        kw.pop("limit", 10),
        transport=httpx.MockTransport(handler),
        **kw,
    )


def test_persistent_etag(tmp_path):
    def respond(r):
        assert "admin@example.org" in r.headers["user-agent"]
        if "if-none-match" in r.headers:
            assert r.headers["if-none-match"] == 'W/"1"'
            return httpx.Response(304)
        return httpx.Response(200, json={"archives": []}, headers={"ETag": 'W/"1"'})

    for status in [200, 304]:
        c = mock(tmp_path, respond, refresh=True)
        assert c.get(URL) == c.get(URL) == {"archives": []}
        assert c.statuses == [status]
        c.close()
    c = mock(tmp_path, lambda r: pytest.fail(), replay=True, limit=1)
    assert c.get(URL) == c.get(URL)
    assert c.budget.used == 1
    c.close()


def test_retry_and_budget(tmp_path):
    waits = []
    c = mock(
        tmp_path,
        lambda r: httpx.Response(429, headers={"Retry-After": "3"}),
        sleep=waits.append,
        limit=3,
    )
    with pytest.raises(Exhausted):
        c.get(URL)
    assert waits == [3, 3] and c.budget.used == 3


def test_redirects_and_closed(tmp_path):
    def handle(r):
        if "/example/" in r.url.path:
            return httpx.Response(301, headers={"Location": endpoint("new", "/games/archives")})
        return httpx.Response(410)

    c = mock(tmp_path, handle)
    with pytest.raises(Gap, match="410"):
        c.get(URL)
    assert c.aliases == {"example": "new"}
    with pytest.raises(Gap):
        c.get("https://bad.example/")
    with pytest.raises(ValueError):
        Client(":memory:", "", 2)


def test_class_and_elo():
    raw = {
        "url": "https://www.chess.com/game/live/12345",
        "end_time": 1700000000,
        "time_class": "bullet",
        "rated": True,
        "rules": "chess",
        "pgn": '[BlackElo "1705"]',
        "white": {"username": "A", "rating": 1700},
        "black": {"username": "B", "rating": 1705},
    }
    assert parse(raw, "daily") is None
    assert parse({**raw, "rated": False}, "bullet") is None
    assert parse({**raw, "rules": "chess960"}, "bullet") is None
    assert comparison(parse(raw, "bullet").black, 1699) == "post"
    with pytest.raises(Gap):
        parse({**raw, "white": {}}, "bullet")
