"""Archive records. Names are display labels. Prefer stable player UUIDs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from .api import NAME, Gap

CLASSES = ("rapid", "blitz", "bullet", "daily")
Key = tuple[int, str]


def utc(t: int) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True, order=True)
class Player:
    uid: str
    name: str = field(compare=False)


@dataclass(frozen=True)
class Side:
    player: Player
    post: int
    pgn: int | None = None


@dataclass(frozen=True)
class Game:
    url: str
    end: int
    pool: str
    white: Side
    black: Side
    archive: str = ""

    @property
    def key(self) -> Key:
        return (self.end, self.url)

    @property
    def month(self) -> str:
        return self.archive or utc(self.end)[:7].replace("-", "/")

    @property
    def players(self) -> tuple[Player, Player]:
        return self.white.player, self.black.player

    def side(self, p: Player) -> Side:
        if p == self.white.player:
            return self.white
        if p == self.black.player:
            return self.black
        raise Gap(f"{p.name} is missing from {self.url}")

    def other(self, p: Player) -> Player:
        self.side(p)
        return self.black.player if p == self.white.player else self.white.player


def parse(raw: dict[str, Any], pool: str) -> Game | None:
    if not isinstance(raw, dict):
        raise Gap("Malformed game entry")
    if (
        raw.get("rated") is False
        or ("rules" in raw and raw["rules"] != "chess")
        or ("time_class" in raw and raw["time_class"] != pool)
    ):
        return None
    if (
        pool not in CLASSES
        or raw.get("rated") is not True
        or raw.get("rules") != "chess"
        or raw.get("time_class") != pool
    ):
        raise Gap("Missing or invalid game classification")
    pgn = raw.get("pgn") or ""

    def side(color: str) -> Side:
        obj = raw.get(color)
        if not isinstance(obj, dict):
            raise Gap("Missing player")
        name, post = obj.get("username"), obj.get("rating")
        if (
            not isinstance(name, str)
            or not re.fullmatch(NAME, name)
            or type(post) is not int
            or post <= 0
        ):
            raise Gap(f"Missing or invalid {color} name or rating")
        uid = obj.get("uuid") or "name:" + name.lower()
        if not isinstance(uid, str):
            raise Gap("Invalid member identifier")
        match = (
            re.search(r"^\[" + color.title() + r'Elo\s+"(\d+)"\]', pgn, re.MULTILINE)
            if isinstance(pgn, str)
            else None
        )
        return Side(Player(uid.lower(), name), post, int(match[1]) if match else None)

    end, url = raw.get("end_time"), raw.get("url")
    if (
        type(end) is not int
        or not (0 < end < 253402300800)
        or not isinstance(url, str)
        or not re.fullmatch(
            r"https://www\.chess\.com/(?:game/(?:live|daily)|live/game|daily/game)/[\w-]+", url
        )
    ):
        raise Gap("Missing or invalid game time or link")
    g = Game(url, end, pool, side("white"), side("black"))
    if g.white.player == g.black.player:
        raise Gap("Identical player identifiers")
    return g


def comparison(s: Side, pre: int | None) -> str:
    if s.pgn is None:
        return "missing"
    if s.pgn == s.post:
        return "both" if pre == s.post else "post"
    if pre is None:
        return "differs from post"
    return "prior" if s.pgn == pre else "neither"
