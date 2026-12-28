"""Small deterministic worlds. All data created here is synthetic."""

from __future__ import annotations

from typing import Any

from .api import Budget, Gap, endpoint
from .model import utc

T0 = 1704067200


class Memory:
    """Charge once per distinct URL like a cold, read-only replay."""

    def __init__(self, records: dict[str, dict[str, Any]], limit: int = 10000) -> None:
        self.records = records
        self.budget = Budget(limit)
        self.aliases: dict[str, str] = {}
        self.requests: list[str] = []

    def get(self, url: str) -> dict[str, Any]:
        if url not in self.requests:
            self.budget.spend()
            self.requests.append(url)
        if url not in self.records:
            raise Gap(f"No archived evidence for {url}")
        return self.records[url]


class World:
    def __init__(self, ratings: dict[str, int]) -> None:
        self.initial = ratings.copy()
        self.ratings = ratings.copy()
        self.rows: list[dict[str, Any]] = []
        self.records: dict[str, dict[str, Any]] = {}

    def play(self, a: str, b: str, da: int, db: int, end: int | None = None) -> None:
        self.ratings[a] += da
        self.ratings[b] += db
        index = len(self.rows) + 1
        t = end or T0 + index * 60
        month = utc(t)[:7].replace("-", "/")

        def side(name: str) -> dict[str, Any]:
            return {"username": name, "uuid": "synthetic-" + name, "rating": self.ratings[name]}

        row = {
            "url": f"https://www.chess.com/game/live/synthetic-{index:06}",
            "end_time": t,
            "white": side(a),
            "black": side(b),
            "time_class": "rapid",
            "rated": True,
            "rules": "chess",
        }
        self.rows.append(row)
        for name in [a, b]:
            url = endpoint(name, "/games/" + month)
            months = self.records.setdefault(endpoint(name, "/games/archives"), {"archives": []})[
                "archives"
            ]
            if url not in months:
                months.append(url)
            self.records.setdefault(url, {"games": []})["games"].append(row)

    def source(self, limit: int = 10000) -> Memory:
        return Memory(self.records, limit)


def known_world() -> World:
    w = World({"Ada": 100, "Bea": 100, "Cy": 100, "Dee": 100})
    w.play("Ada", "Bea", -20, 15)
    w.play("Bea", "Cy", -23, 25)
    w.play("Cy", "Ada", -25, 25)
    w.play("Ada", "Dee", 5, -3)
    return w
