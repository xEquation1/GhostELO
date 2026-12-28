"""Resolve the current wallet into disjoint shares, with a max-heap of donor branches."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from itertools import count

from .api import Exhausted, Gap
from .history import History, Seed
from .ledger import Change
from .model import Game, Player


@dataclass(frozen=True)
class Entry:
    player: Player
    game: Game
    change: Change
    earlier: Game | None


@dataclass(frozen=True)
class Part:
    kind: str
    owner: Player
    amount: float
    path: tuple[Game, ...]
    reason: str = ""


@dataclass
class Ancestry:
    seed: Seed
    current: int
    latest: Game | None
    direct: list[Part] = field(default_factory=list)
    origins: list[Part] = field(default_factory=list)
    expanded: list[Part] = field(default_factory=list)
    audit: dict[tuple[Player, str], Entry] = field(default_factory=dict)
    stopped: str = ""
    requests: int = 0

    def check(self) -> None:
        for parts in (self.direct, self.origins):
            if not math.isclose(
                math.fsum(x.amount for x in parts), self.current, abs_tol=1e-7, rel_tol=1e-9
            ):
                raise ArithmeticError("Incomplete ancestry partition")


def latest(h: History, seed: Seed) -> Game | None:
    for month in reversed(h.months(seed.root.name)):
        if month < seed.month:
            break
        games = h.page(seed.root, month)
        if games:
            return games[-1]
    return None


def ancestry(h: History, seed: Seed, branches: int = 20) -> Ancestry:
    """Start from the most recent post. Each branch walks a donor strictly before a gift."""
    if branches < 0:
        raise ValueError("Negative branch limit")
    final = latest(h, seed)
    if final is None:
        raise Gap("Cannot establish latest post")
    root = seed.root
    out = Ancestry(seed, final.side(root).post, final)
    queue: list[tuple[float, int, Part, Entry]] = []
    serial = count()

    def record(p: Player, g: Game) -> Entry:
        key = (p, g.url)
        if key not in out.audit:
            if p == root and seed.assumed and g.end == seed.after[0] and h.previous(p, g) is None:
                pre, earlier = seed.rating, None
            else:
                pre, earlier = h.prior(p, g)
            out.audit[key] = Entry(p, g, Change(pre, g.side(p).post), earlier)
        return out.audit[key]

    def finish(part: Part, direct: bool) -> None:
        if part.amount > 0:
            if direct:
                out.direct.append(part)
            out.origins.append(part)

    def uncertain(p: Player, amount: float, path: tuple[Game, ...], why: str, direct: bool) -> None:
        finish(Part("Unexplored", p, amount, path, why), direct)

    def error(exc: Gap | Exhausted) -> str:
        if isinstance(exc, Exhausted):
            out.stopped = str(exc)
        else:
            h.notes.add(str(exc))
        return str(exc)

    def walk(p: Player, g: Game | None, amount: float, path: tuple[Game, ...]) -> None:
        # In reverse, losses change the fraction of the earlier wallet, not
        # the number of present-day points still needing an explanation.
        direct = not path
        gains: list[tuple[float, Game, int]] = []
        while g is not None and amount > 0:
            if p == root and g.key <= seed.after:
                if g.key == seed.after:
                    finish(Part("Starting", p, amount, path), direct)
                else:
                    uncertain(p, amount, path, "Earlier than the selected root window", direct)
                break
            try:
                rec = record(p, g)
            except (Gap, Exhausted) as exc:
                uncertain(p, amount, path + (g,), error(exc), direct)
                break
            if rec.change.gain:
                portion = amount * rec.change.gain / rec.change.post
                gains.append((portion, g, rec.change.gain))
                amount -= portion
            g = rec.earlier
        else:
            if amount > 0:
                finish(Part("Starting", p, amount, path, "Assumed opening rating"), direct)

        # First establish the direct contribution of each gain, largest first.
        for value, game, gain in sorted(gains, key=lambda row: -row[0]):
            donor = game.other(p)
            trail = path + (game,)
            try:
                entry = record(donor, game)
            except (Gap, Exhausted) as exc:
                uncertain(donor, value, trail, error(exc), direct)
                continue
            contribution = value * (min(gain, entry.change.loss) / gain)
            if value > contribution:
                finish(Part("Minted", p, value - contribution, trail), direct)
            if contribution > 0:
                part = Part("Opponent", donor, contribution, trail)
                if direct:
                    out.direct.append(part)
                heapq.heappush(queue, (-contribution, next(serial), part, entry))

    # Leave room for earlier origins even on accounts with hundreds of direct donors.
    budget = h.source.budget
    original_limit = budget.limit
    reserve = (
        (budget.limit - budget.used) // 3 if branches and budget.limit - budget.used >= 12 else 0
    )
    budget.limit -= reserve
    try:
        walk(root, final, float(out.current), ())
    finally:
        budget.limit = original_limit
    if reserve and queue and out.stopped.startswith("Request "):
        h.notes.add(
            "Direct sources partially resolved. One third of the ancestry budget was reserved for earlier origins."
        )
        out.stopped = ""
    while queue and len(out.expanded) < branches and not out.stopped:
        _, _, part, entry = heapq.heappop(queue)
        out.expanded.append(part)
        walk(part.owner, entry.earlier, part.amount, part.path)
    for _, _, part, _ in queue:
        uncertain(part.owner, part.amount, part.path, out.stopped or "Branch limit", False)
    out.requests = h.source.budget.used
    out.check()
    return out
