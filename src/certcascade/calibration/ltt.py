"""Learn-Then-Test with fixed-sequence testing (docs/08 §4).

Candidates are tested in a PRE-SPECIFIED order (chosen without the calibration data, e.g.
from the train split), from conservative to permissive. Testing stops at the first
candidate that fails; every candidate before it is certified. Family-wise error <= δ for
any fixed order. Across several independent families (task types) use δ / families
(Bonferroni), see `split_delta`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class LTTResult(Generic[T]):
    certified: list[T]
    p_values: list[float]  # p-value of each tested candidate, in order
    stopped_at: int | None  # index of the first failing candidate (None = all passed)


def fixed_sequence(candidates: Sequence[T], p_of: Callable[[T], float],
                   delta: float) -> LTTResult[T]:
    certified: list[T] = []
    ps: list[float] = []
    for i, c in enumerate(candidates):
        p = p_of(c)
        ps.append(p)
        if p > delta:
            return LTTResult(certified, ps, i)
        certified.append(c)
    return LTTResult(certified, ps, None)


def split_delta(delta: float, families: int) -> float:
    return delta / max(1, families)
