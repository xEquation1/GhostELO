"""Continuous ownership under three policies and conditional dilution scenarios."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import expm1, log
from statistics import fmean

import numpy as np

from .api import Exhausted, Gap
from .forward import Forward, trace
from .history import History, Seed
from .model import Game


@dataclass(frozen=True)
class Point:
    index: int
    game: Game | None
    rating: int
    factor: float
    pro: float
    fifo: float
    lifo: float
    home: float


def retention(result: Forward) -> list[Point]:
    """Tag the opening lot. Returned points are new arrivals for uninterrupted survival."""
    origin = result.seed.rating
    root = result.seed.root
    points = [Point(0, None, origin, 1.0, origin, origin, origin, origin)]
    for step in result.steps:
        if root not in step.changes:
            continue
        c = step.changes[root]
        last = points[-1]
        if last.rating != c.pre:
            raise ArithmeticError("Discontinuous root wallet")
        points.append(
            Point(
                len(points),
                step.game,
                c.post,
                c.survival,
                last.pro * c.survival,
                max(0, last.fifo - c.loss),
                min(last.lifo, c.post),
                step.home,
            )
        )
    return points


@dataclass(frozen=True)
class Horizon:
    observed: int | None
    geometric: float | None
    mean_dilution: float | None


def half_life(points: list[Point]) -> Horizon:
    if len(points) < 2:
        return Horizon(None, None, None)
    crossed = next((p.index for p in points if p.pro <= points[0].pro / 2), None)
    drift = fmean(log(p.factor) for p in points[1:])
    return Horizon(crossed, log(0.5) / drift if drift < 0 else None, -expm1(drift))


@dataclass(frozen=True)
class Forecast:
    low: list[float]
    median: list[float]
    high: list[float]
    paths: int
    seed: int


def forecast(points: list[Point], games: int = 100, paths: int = 4000, seed: int = 42) -> Forecast:
    """i.i.d. bootstrap of empirical retained fractions. Never impute outcomes."""
    if len(points) < 2:
        raise ValueError("Need at least one observed rating change or unchanged game")
    if not 1 <= games <= 2000 or not 1 <= paths <= 100000:
        raise ValueError("Invalid simulation size")
    rng = np.random.default_rng(seed)
    factors = np.array([p.factor for p in points[1:]])
    active = np.full(paths, points[-1].pro, dtype=float)
    quantiles = np.empty((3, games + 1))
    quantiles[:, 0] = active[0]
    for k in range(1, games + 1):
        active *= rng.choice(factors, paths)
        quantiles[:, k] = np.quantile(active, [0.05, 0.50, 0.95])
    low, middle, high = quantiles.tolist()
    return Forecast(low, middle, high, paths, seed)


@dataclass
class Trial:
    epsilon: float
    limit: int
    result: Forward | None
    error: str = ""


def study(
    factory: Callable[[int], tuple[History, Seed]], epsilons: Iterable[float], limits: Iterable[int]
) -> list[Trial]:
    """Each factory must supply a fresh offline cache with a cold URL counter."""
    trials = []
    limits = list(limits)
    for eps in epsilons:
        for limit in limits:
            try:
                h, seed = factory(limit)
                result = trace(h, seed, eps)
                trials.append(Trial(eps, limit, result, result.stopped))
            except (Gap, Exhausted) as exc:
                trials.append(Trial(eps, limit, None, str(exc)))
    return trials
