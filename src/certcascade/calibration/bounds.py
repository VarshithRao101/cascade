"""Exact binomial tests and bounds (docs/08 §3). Pure functions, no I/O.

H0: risk > ε. Observing k errors in n exchangeable items, the exact p-value is
    p = P(Bin(n, ε) <= k).
Rejecting H0 when p <= δ certifies risk <= ε with error probability <= δ. This is
equivalent to the one-sided Clopper–Pearson upper bound being <= ε.
"""

from __future__ import annotations

import math


def _log_pmf(i: int, n: int, p: float) -> float:
    return (math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * math.log(p) + (n - i) * math.log1p(-p))


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(Bin(n, p) <= k), computed in log space (stable for n in the tens of thousands)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    logs = [_log_pmf(i, n, p) for i in range(k + 1)]
    m = max(logs)
    return min(1.0, math.exp(m) * sum(math.exp(x - m) for x in logs))


def p_value(k: int, n: int, epsilon: float) -> float:
    """Exact p-value for H0: risk > epsilon (small p = evidence that risk <= epsilon)."""
    if n == 0:
        return 1.0
    return binom_cdf(k, n, epsilon)


def clopper_pearson_ucb(k: int, n: int, alpha: float) -> float:
    """One-sided (1 - alpha) upper confidence bound on a binomial rate."""
    if n == 0 or k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(80):  # bisection: find largest p with P(Bin(n,p) <= k) >= alpha
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def clopper_pearson_lcb(k: int, n: int, alpha: float) -> float:
    """One-sided (1 - alpha) lower confidence bound on a binomial rate."""
    if n == 0 or k == 0:
        return 0.0
    return 1.0 - clopper_pearson_ucb(n - k, n, alpha)


def certify(k: int, n: int, epsilon: float, delta: float) -> tuple[bool, float]:
    p = p_value(k, n, epsilon)
    return p <= delta, p
