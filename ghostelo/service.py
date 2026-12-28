"""Tie the two independent questions to one immutable cutoff and one class."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from .analysis import Trial, study
from .api import Client, Exhausted, Gap
from .backward import Ancestry, ancestry
from .forward import Forward, trace
from .history import History, Seed, Source
from .snapshot import CUTOFF, USER, WINDOW, sample
from .world import T0, known_world


@dataclass(frozen=True)
class Config:
    mode: str = "Saved replay"
    user: str = USER
    pool: str = "rapid"
    until: int = CUTOFF
    recent: int | None = WINDOW
    assumptions: dict[str, int] = field(default_factory=dict)
    epsilon: float = 1
    forward_limit: int = 40
    backward_limit: int = 5
    branches: int = 0

    @staticmethod
    def demo() -> Config:
        return Config(
            "Synthetic", "Ada", "rapid", T0 + 240, None, known_world().initial, 0, 20, 10, 20
        )


@dataclass
class Report:
    cfg: Config
    forward: Forward
    backward: Ancestry | None
    notes: list[str]
    assumptions: list[tuple[str, int]]
    backward_used: int
    statuses: list[int]
    cache_hits: int
    back_error: str = ""


@contextmanager
def source(
    cfg: Config,
    limit: int,
    db: Path,
    contact: str = "",
    offline: bool = False,
    refresh: bool = False,
) -> Iterator[Source]:
    if cfg.mode == "Saved replay":
        if (cfg.user, cfg.pool, cfg.until, cfg.recent, cfg.assumptions) != (
            USER,
            "rapid",
            CUTOFF,
            WINDOW,
            {},
        ):
            raise ValueError("The saved case has a fixed window")
        yield sample(limit)
    elif cfg.mode == "Synthetic":
        yield known_world().source(limit)
    elif cfg.mode == "Chess.com":
        client = Client(db, contact, limit, replay=offline, refresh=refresh)
        try:
            yield client
        finally:
            client.close()
    else:
        raise ValueError("Invalid data source")


def prepare(cfg: Config, src: Source) -> tuple[History, Seed]:
    h = History(src, cfg.pool, cfg.until, cfg.assumptions)
    return h, h.seed(cfg.user, cfg.recent)


def launch(cfg: Config, db: Path, contact: str = "", refresh: bool = False) -> Report:
    with source(cfg, cfg.forward_limit, db, contact, refresh=refresh) as src:
        h, seed = prepare(cfg, src)
        f = trace(h, seed, cfg.epsilon)
        back_error = ""
        b = None
        # A rate-limit pause applies to the full run. A normal forward budget
        # stop still allows a separately budgeted ancestry query.
        if f.stopped.startswith("Service paused"):
            back_error = f.stopped
        else:
            src.budget.limit = src.budget.used + cfg.backward_limit
            try:
                b = ancestry(h, seed, cfg.branches)
            except (Gap, Exhausted) as exc:
                back_error = str(exc)
        return Report(
            cfg,
            f,
            b,
            sorted(h.notes),
            sorted(h.used_assumptions),
            src.budget.used - f.requests,
            src.statuses if isinstance(src, Client) else [],
            src.hits if isinstance(src, Client) else 0,
            back_error,
        )


def sensitivity(cfg: Config, eps: list[float], limits: list[int], db: Path) -> list[Trial]:
    # One context per trial. No credentials and no path to a live HTTP request.
    rows = []
    for epsilon in eps:
        for limit in limits:
            with source(cfg, limit, db, offline=True) as src:
                rows.extend(study(lambda _: prepare(cfg, src), [epsilon], [limit]))
    return rows
