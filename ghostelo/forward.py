"""Lazy chronological merge of holder timelines and month boundaries."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import count

from .api import Exhausted, Gap
from .history import History, Seed, month_start
from .ledger import Change, split
from .model import Game, Key, Player, utc


@dataclass(frozen=True)
class Move:
    sender: Player
    recipient: Player
    sent: float = 0
    burned: float = 0
    unresolved: float = 0
    reason: str = ""

    @property
    def removed(self) -> float:
        return self.sent + self.burned + self.unresolved


@dataclass(frozen=True)
class Step:
    game: Game
    changes: dict[Player, Change]
    moves: list[Move]
    home: float
    priors: dict[Player, str]
    burned: float
    unresolved: float


@dataclass
class Forward:
    seed: Seed
    until: int
    held: dict[Player, float]
    ratings: dict[Player, int]
    reached: Key
    burned: float = 0
    unresolved: float = 0
    steps: list[Step] = field(default_factory=list)
    gaps: list[tuple[int, Player, float, str]] = field(default_factory=list)
    stopped: str = ""
    requests: int = 0

    @property
    def total(self) -> float:
        return math.fsum(self.held.values()) + self.burned + self.unresolved

    @property
    def as_of(self) -> str:
        if not self.stopped:
            return utc(self.until) + " UTC"
        if self.reached == self.seed.after:
            return self.seed.label
        return utc(self.reached[0]) + " UTC · " + self.reached[1].split("/")[-1]

    def check(self) -> None:
        if not math.isclose(self.total, self.seed.rating, rel_tol=1e-9, abs_tol=1e-7):
            raise ArithmeticError("Conservation failed")


def following(month: str) -> int:
    year, m = map(int, month.split("/"))
    return int(datetime(year + (m == 12), m % 12 + 1, 1, tzinfo=UTC).timestamp())


def trace(h: History, seed: Seed, epsilon: float = 0.01) -> Forward:
    if not math.isfinite(epsilon) or epsilon < 0:
        raise ValueError("Epsilon must be finite and nonnegative")
    root = seed.root
    out = Forward(seed, h.until, {root: float(seed.rating)}, {root: seed.rating}, seed.after)
    # A month gate sorts before any game in that month. It prevents advancing a
    # different timeline past a still-unread page when requests run out.
    queue: list[tuple[Key, int, Player, Game | None]] = []
    serial = count()
    scheduled: set[str] = set()
    blocked: set[Player] = set()
    last = {root: seed.after[1]}

    def enqueue(p: Player, month: str, after: Key) -> None:
        for g in h.page(p, month):
            if g.key > after and g.url not in scheduled:
                scheduled.add(g.url)
                heapq.heappush(queue, (g.key, next(serial), p, g))
        if month < h.last_month:
            heapq.heappush(queue, ((following(month), ""), next(serial), p, None))

    def lose_coverage(p: Player, t: int, why: str) -> None:
        # Past information about this tag is kept. No claim about its location
        # after this boundary survives.
        amount = out.held.pop(p)
        del out.ratings[p]
        blocked.add(p)
        out.unresolved += amount
        out.gaps.append((t, p, amount, why))
        h.notes.add(why)

    def play(g: Game) -> None:
        active = [p for p in g.players if p in out.ratings]
        changes = {p: Change(out.ratings[p], g.side(p).post) for p in active}
        priors = {p: last[p] for p in active}
        moves = []
        new: list[Player] = []
        for p in active:
            change = changes[p]
            h.audit(p, g, change.pre)
            tag = out.held[p]
            if not change.loss or not tag:
                continue
            q = g.other(p)
            if q not in changes:
                # Only a tagged debit can trigger the counterparty lookup.
                # Its immediately preceding post is indispensable to cap the credit.
                try:
                    if q in blocked:
                        raise Gap(f"Coverage lost for {q.name}")
                    prior, previous = h.prior(q, g)
                    priors[q] = previous.url if previous else ""
                    changes[q] = Change(prior, g.side(q).post)
                except Gap as exc:
                    h.notes.add(str(exc))
                    moves.append(
                        Move(p, q, unresolved=change.loss * tag / change.pre, reason=str(exc))
                    )
                    continue
            f = split(change, changes[q], tag)
            if q not in out.held and f.sent < epsilon and f.sent > 0:
                moves.append(Move(p, q, burned=f.burned, unresolved=f.sent, reason="Below epsilon"))
            else:
                moves.append(Move(p, q, f.sent, f.burned))
                if f.sent > 0 and q not in out.held:
                    new.append(q)
        # No network calls between constructing changes and committing this game.
        for p in active + new:
            out.ratings[p] = g.side(p).post
            last[p] = g.url
        for m in moves:
            out.held[m.sender] -= m.removed
            if m.sent:
                out.held[m.recipient] = out.held.get(m.recipient, 0) + m.sent
            out.burned += m.burned
            out.unresolved += m.unresolved
        out.steps.append(
            Step(g, changes, moves, out.held[root], priors, out.burned, out.unresolved)
        )
        out.reached = g.key
        for p in new:
            enqueue(p, g.month, g.key)

    try:
        enqueue(root, utc(seed.after[0])[:7].replace("-", "/"), seed.after)
        while queue:
            key, _, player, game = heapq.heappop(queue)
            if game is not None:
                if key <= out.reached:
                    raise ArithmeticError("Non-increasing event time")
                play(game)
                continue
            try:
                month = next((m for m in h.months(player.name) if month_start(m) >= key[0]), None)
                if month:
                    # Skip empty months without charging for a later page too soon.
                    if month_start(month) > key[0]:
                        heapq.heappush(
                            queue, ((month_start(month), ""), next(serial), player, None)
                        )
                    else:
                        enqueue(player, month, key)
            except Gap as exc:
                if player == root:
                    raise
                lose_coverage(player, key[0], str(exc))
    except (Exhausted, Gap) as exc:
        out.stopped = str(exc)
    out.requests = h.source.budget.used
    out.check()
    return out
