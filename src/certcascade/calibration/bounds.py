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


# ---------------------------------------------------------------- bounded losses (N2, P5)
# Session losses are means over turns, in [0, 1] but not binary, so the exact binomial test
# does not apply. Two valid p-values for H0: E[loss] > ε, combined by Bonferroni.

def _h1(a: float, b: float) -> float:
    a = min(max(a, 1e-12), 1 - 1e-12)
    return a * math.log(a / b) + (1 - a) * math.log((1 - a) / (1 - b))


def hb_p_value(losses: list[float], epsilon: float) -> float:
    """Hoeffding–Bentkus p-value (Bates et al. 2021, RCPS), valid for losses in [0, 1]."""
    n = len(losses)
    if n == 0:
        return 1.0
    r = sum(losses) / n
    hoeffding = math.exp(-n * _h1(min(r, epsilon), epsilon))
    bentkus = math.e * binom_cdf(math.ceil(n * r), n, epsilon)
    return min(1.0, hoeffding, bentkus)


def wsr_p_value(losses: list[float], epsilon: float, delta: float = 0.1) -> float:
    """Waudby-Smith–Ramdas betting p-value (anytime-valid): capital
    K_t = Π (1 + λ_i (ε - x_i)) is a nonnegative supermartingale under H0: E[x] >= ε, so
    p = 1 / max_t K_t (Ville). λ_i is predictable (uses x_1..x_{i-1} only)."""
    n = len(losses)
    if n == 0:
        return 1.0
    cap, best, mean, var = 1.0, 1.0, 0.5 * epsilon, 0.25
    lam_max = 0.75 / (1.0 - epsilon)
    for i, x in enumerate(losses, 1):
        lam = min(lam_max, math.sqrt(2 * math.log(1 / delta) / (n * max(var, 1e-6))))
        cap *= 1.0 + lam * (epsilon - x)
        best = max(best, cap)
        mean_new = mean + (x - mean) / (i + 1)
        var = var + ((x - mean) * (x - mean_new) - var) / (i + 1)
        mean = mean_new
    return min(1.0, 1.0 / best)


def bounded_p_value(losses: list[float], epsilon: float, delta: float = 0.1) -> float:
    """min of HB and WSR, Bonferroni-corrected (x2): valid whichever is tighter."""
    return min(1.0, 2.0 * min(hb_p_value(losses, epsilon), wsr_p_value(losses, epsilon, delta)))
