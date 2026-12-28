"""Freeze a minimal real case study from a populated SQLite cache, or replay it offline."""

from __future__ import annotations

import json
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .api import Client, Exhausted, endpoint
from .backward import ancestry
from .forward import trace
from .history import History
from .model import Game
from .world import Memory

SAMPLE = Path(__file__).with_name("rapid.json")
CUTOFF = 1798405361
USER = "xEquation"
WINDOW = 10


class Snapshot(Memory):
    def get(self, url: str) -> dict[str, Any]:
        if url not in self.records:
            raise Exhausted("The next page is outside the saved snapshot")
        return super().get(url)


def sample(limit: int = 100) -> Snapshot:
    """This is a fixed window, not a substitute for the complete monthly endpoints."""
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    records: dict[str, dict[str, Any]] = {}
    for user, ids in payload["pages"].items():
        games = []
        for gid in ids:
            data = payload["games"][gid].copy()
            tags = []
            for color in ("white", "black"):
                side = data[color]
                if side["pgn"] is not None:
                    tags.append(f'[{color.title()}Elo "{side["pgn"]}"]')
                data[color] = {
                    "username": side["player"]["name"],
                    "uuid": side["player"]["uid"],
                    "rating": side["post"],
                }
            games.append(
                {
                    "url": data["url"],
                    "white": data["white"],
                    "black": data["black"],
                    "end_time": data["end"],
                    "time_class": data["pool"],
                    "rated": True,
                    "rules": "chess",
                    "pgn": "\n".join(tags),
                }
            )
        records[endpoint(user, "/games/2026/12")] = {"games": games}
    # The index contains only the month intersecting this ten-game case.
    records[endpoint(USER, "/games/archives")] = {"archives": [endpoint(USER, "/games/2026/12")]}
    return Snapshot(records, limit)


def freeze(db: Path, target: Path) -> None:
    c = Client(db, "", 100, replay=True)
    try:
        h = History(c, "rapid", CUTOFF)
        seed = h.seed(USER, WINDOW)
        out = trace(h, seed, 1.0)
        back = ancestry(h, seed, 0)
        if out.stopped or back.stopped or h.notes or out.gaps:
            raise ValueError("Populate the full forward and direct ancestry case before freezing")
        starts = {USER.lower(): seed.after}

        def include_predecessor(game: Game) -> None:
            for p in game.players:
                name = p.name.lower()
                if name == USER.lower() or (name in starts and starts[name] <= game.key):
                    continue
                prior = h.previous(p, game)
                if prior is None:
                    raise ValueError("Predecessor missing")
                starts[name] = prior.key

        for step in out.steps:
            if step.moves:
                include_predecessor(step.game)
        for part in back.direct:
            if part.path:
                include_predecessor(part.path[0])
        games = {}
        pages = {}
        for name, first in starts.items():
            rows = h.pages[name, "2026/12"]
            suffix = [g for g in rows if g.key >= first]
            for g in suffix:
                games[g.url.split("/")[-1]] = asdict(g)
            pages[name] = [g.url.split("/")[-1] for g in suffix]
        target.write_text(
            json.dumps({"cutoff": CUTOFF, "pages": pages, "games": games}, sort_keys=True, indent=1)
            + "\n",
            encoding="utf-8",
        )
    finally:
        c.close()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    freeze(args.db, args.target)
