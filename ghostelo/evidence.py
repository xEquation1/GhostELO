"""Rows shared by interactive inspection and CSV downloads."""

from __future__ import annotations

from typing import Any

from .backward import Ancestry, Part
from .forward import Step
from .ledger import Change
from .model import Game, Player, comparison, utc


def link(url: str) -> str | None:
    return url if url and "/synthetic-" not in url else None


def movement(s: Step) -> dict[str, Any]:
    g = s.game

    def describe(p: Player) -> str:
        c = s.changes.get(p)
        return f"{p.name}   {c.post - c.pre:+d}" if c else p.name + "   —"

    return {
        "Game": link(g.url),
        "UTC": utc(g.end),
        "White": describe(g.players[0]),
        "Black": describe(g.players[1]),
        "Sent": sum(m.sent for m in s.moves),
        "Burned": sum(m.burned for m in s.moves),
        "Unresolved": sum(m.unresolved for m in s.moves),
        "Home": s.home,
        "Detail": " · ".join(m.reason for m in s.moves if m.reason),
        "ID": g.url.split("/")[-1],
    }


def rating(p: Player, g: Game, change: Change | None, prior: str | None) -> dict[str, Any]:
    side = g.side(p)
    before = change.pre if change else None
    return {
        "Game": link(g.url),
        "Player": p.name,
        "Pre": before,
        "Post": side.post,
        "Change": side.post - before if before is not None else None,
        "PGN Elo": side.pgn,
        "Matches": comparison(side, before),
        "Prior game": link(prior or ""),
        "Source": "Not needed or unknown"
        if change is None
        else "Assumption"
        if prior == ""
        else "Previous post",
        "UTC": utc(g.end),
        "ID": g.url.split("/")[-1],
    }


def ratings(steps: list[Step]) -> list[dict[str, Any]]:
    return [
        rating(p, s.game, s.changes.get(p), s.priors.get(p)) for s in steps for p in s.game.players
    ]


def evidence(a: Ancestry, parts: list[Part]) -> list[dict[str, Any]]:
    # Include each earlier wallet path and all intervening games that affect the
    # surviving fraction. For the opening lot this is the entire home ledger.
    selected: set[tuple[Player, str]] = set()
    for part in parts:
        p = a.seed.root
        current = a.latest
        for game in (*part.path, None):
            while current is not None and (game is None or current.key >= game.key):
                key = (p, current.url)
                selected.add(key)
                entry = a.audit.get(key)
                current = entry.earlier if entry else None
            if game is not None:
                p = game.other(p)
                donor = a.audit.get((p, game.url))
                selected.add((p, game.url))
                current = donor.earlier if donor and game != part.path[-1] else None
                if game == part.path[-1] and part.kind == "Starting" and donor:
                    current = donor.earlier
    ordered = sorted(
        (a.audit[k] for k in selected if k in a.audit),
        key=lambda x: (x.game.key, x.player.uid),
        reverse=True,
    )
    return [rating(e.player, e.game, e.change, e.earlier.url if e.earlier else "") for e in ordered]
