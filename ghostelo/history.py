"""Demand-driven archive access. Only a complete earlier page can establish a prior."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any, Protocol

from .api import BASE, Budget, Gap, endpoint
from .model import CLASSES, Game, Key, Player, parse, utc


class Source(Protocol):
    budget: Budget
    aliases: dict[str, str]

    def get(self, url: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Seed:
    root: Player
    rating: int
    after: Key
    assumed: bool
    month: str

    @property
    def label(self) -> str:
        return (
            ("Assumed before first game" if self.assumed else "Recorded post-game")
            + " · "
            + utc(self.after[0])
            + " UTC"
        )


def month_start(month: str) -> int:
    return int(datetime.strptime(month, "%Y/%m").replace(tzinfo=UTC).timestamp())


class History:
    """One class, fixed inclusive cutoff and one shared cache per run."""

    def __init__(
        self, source: Source, pool: str, until: int, assumptions: dict[str, int] | None = None
    ) -> None:
        if pool not in CLASSES:
            raise ValueError("Unknown time class")
        self.source, self.pool, self.until = source, pool, until
        self.last_month = utc(until)[:7].replace("-", "/")
        self.assumptions = {n.lower(): v for n, v in (assumptions or {}).items()}
        if any(type(v) is not int or v < 1 for v in self.assumptions.values()):
            raise ValueError("Assumed ratings must be positive integers")
        self.used_assumptions: set[tuple[str, int]] = set()
        self.notes: set[str] = set()
        self.pages: dict[tuple[str, str], list[Game]] = {}
        self.indices: dict[str, list[str]] = {}
        self.known: dict[str, Game] = {}
        self.validated: set[tuple[str, str, str]] = set()

    def months(self, name: str) -> list[str]:
        lower = name.lower()
        if lower not in self.indices:
            payload = self.source.get(endpoint(name, "/games/archives"))
            values = payload.get("archives")
            if not isinstance(values, list):
                raise Gap(f"Missing archive index for {name}")
            months = set()
            for value in values:
                if not isinstance(value, str) or not value.startswith(BASE):
                    raise Gap("Bad archive index")
                stamp = value[-7:]
                owner = value[len(BASE) :].split("/")[0]
                if value.lower() != endpoint(owner, "/games/" + stamp):
                    raise Gap("Unexpected archive month")
                try:
                    month_start(stamp)
                except ValueError as err:
                    raise Gap("Invalid archive month") from err
                if stamp <= self.last_month:
                    months.add(stamp)
            self.indices[lower] = sorted(months)
        return self.indices[lower]

    def _read(self, name: str, month: str) -> list[Game]:
        key = (name.lower(), month)
        if key in self.pages:
            return self.pages[key]
        rows = self.source.get(endpoint(name, "/games/" + month)).get("games")
        if not isinstance(rows, list):
            raise Gap(f"Missing games for {name}, {month}")
        found: dict[str, Game] = {}
        for raw in rows:
            g = parse(raw, self.pool)
            if g is None or g.end > self.until:
                continue
            if g.month != month:
                boundary = month_start(g.month)
                if g.end - boundary >= 86400 or utc(boundary - 1)[:7].replace("-", "/") != month:
                    raise Gap(f"Game outside archive month {g.url}")
                self.notes.add(
                    f"UTC month boundary in {month}. Preserved archive labels and sorted by finish time."
                )
                g = replace(g, archive=month)
            before = self.known.get(g.url)
            if before and (
                before.end != g.end
                or before.players != g.players
                or before.white.post != g.white.post
                or before.black.post != g.black.post
            ):
                raise Gap(f"Inconsistent copies of {g.url}")
            found[g.url] = g
            self.known[g.url] = g
        games = sorted(found.values(), key=lambda g: g.key)
        for first, second in pairwise(games):
            if first.end == second.end:
                self.notes.add(
                    f"{name} has multiple results at {utc(first.end)} UTC. URL breaks the tie."
                )
        self.pages[key] = games
        return games

    def page(self, p: Player, month: str) -> list[Game]:
        games = self._read(p.name, month)
        if (month, p.uid, p.name.lower()) not in self.validated:
            for g in games:
                member = g.side(p).player
                if member.name.lower() != p.name.lower():
                    self.notes.add(f"Same member ID under {p.name} and {member.name}")
                if member.uid.startswith("name:"):
                    self.notes.add(f"No UUID for {member.name}. Identity relies on the username.")
            self.validated.add((month, p.uid, p.name.lower()))
        return games

    def seed(self, username: str, recent: int | None = None) -> Seed:
        """If recent=N use the post before the last N games, when available."""
        name = username.strip().lower()
        if recent is not None and recent < 1:
            raise ValueError("Window must be positive")
        months = self.months(name)
        ordered = months if recent is None else list(reversed(months))
        games: list[Game] = []
        for month in ordered:
            games = self._read(name, month) + games
            if games and (recent is None or len(games) > recent):
                break
        if not games:
            raise Gap(f"No rated standard {self.pool} games for {username} through this date")
        canonical = name
        for _ in range(5):
            canonical = self.source.aliases.get(canonical, canonical)
        first = games[0]
        matches = [p for p in first.players if p.name.lower() in (name, canonical)]
        if len(matches) != 1:
            raise Gap("Cannot establish player identity. Try the current username.")
        p = matches[0]
        for game in games:
            game.side(p)
        if canonical != name:
            self.notes.add(f"Archive redirected from {name} to {canonical}")
        if recent is not None and len(games) > recent:
            anchor = games[-recent - 1]
        elif name in self.assumptions:
            rating = self.assumptions[name]
            self.used_assumptions.add((p.name, rating))
            return Seed(p, rating, (first.end, ""), True, first.month)
        else:
            anchor = first
        return Seed(p, anchor.side(p).post, anchor.key, False, anchor.month)

    def previous(self, p: Player, at: Game) -> Game | None:
        """Locate a same-class predecessor. Confirm that the shared game is present."""
        rows = self.page(p, at.month)
        i = bisect_left(rows, at.key, key=lambda g: g.key)
        if i == len(rows) or rows[i].key != at.key:
            raise Gap(f"{p.name}'s archive omits {at.url}")
        if i:
            return rows[i - 1]
        months = self.months(p.name)
        if at.month not in months:
            raise Gap(f"Inconsistent archive index for {p.name} in {at.month}")
        for month in reversed(months[: months.index(at.month)]):
            prior = self.page(p, month)
            if prior:
                return prior[-1]
        return None

    def prior(self, p: Player, at: Game) -> tuple[int, Game | None]:
        earlier = self.previous(p, at)
        if earlier is not None:
            value = earlier.side(p).post
        elif p.name.lower() in self.assumptions:
            value = self.assumptions[p.name.lower()]
            self.used_assumptions.add((p.name, value))
        else:
            raise Gap(f"{p.name} has no known rating before their first game ({at.url})")
        self.audit(p, at, value)
        return value, earlier

    def audit(self, p: Player, g: Game, pre: int) -> None:
        side = g.side(p)
        if abs(side.post - pre) >= 100:
            self.notes.add(
                f"Large change for {p.name}: {pre} to {side.post} at {g.url}. Check for adjustments."
            )
        if side.pgn is not None and side.pgn != side.post:
            self.notes.add(
                f"PGN tag {side.pgn} differs from post {side.post} for {p.name} at {g.url}"
            )
