"""Experimental candidate filter. No access to control assignments or the verifier."""

from math import exp

from .contracts import Hypothesis
from .measure import Analysis


def vector(a: Analysis, p: Hypothesis) -> tuple[float, ...]:
    hits = [f for f in a.features if f.task in p.refs]
    return (
        1.0,
        len(hits) / 6,
        min(x.excess[p.mechanism] for x in hits) / 300,
        sum(
            max(v for v in [0.0, *(t for k, t in x.excess.items() if k != p.mechanism)]) < 100
            for x in hits
        )
        / 6,
        float(bool(a.issues)),
        max(x.unknown_ms for x in hits) / 300,
        len(a.episodes) / 2,
    )


def score(x: tuple[float, ...], weights: tuple[float, ...]) -> float:
    z = sum(t * v for t, v in zip(x, weights, strict=True))
    return 1 / (1 + exp(-max(-32, min(32, z))))


def order(
    a: Analysis, pool: tuple[Hypothesis, ...], weights: tuple[float, ...]
) -> tuple[tuple[Hypothesis, ...], tuple[Hypothesis, ...], list[float]]:
    values = [score(vector(a, p), weights) for p in pool]
    indices = sorted(range(len(pool)), key=lambda i: -values[i])
    return tuple(pool[i] for i in indices if values[i] >= 0.5), tuple(pool[i] for i in indices), values
