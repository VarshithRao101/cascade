"""N5 traffic-mix monitor (D-101): label-free detection of traffic drift.

Calibration stores, per task family, quantile bins of the difficulty scores it was certified
on. Live traffic keeps the last WINDOW scores per family; every EVERY queries a chi-square
test compares them with the reference. A shift that is significant (p < P_MAX) AND large
(total variation >= TV_MIN) means the certificate's calibration population no longer matches
the traffic, so the family's non-strongest cells are revoked (fail-safe up). No labels spent.
"""

from __future__ import annotations

import threading
from collections import deque

BINS, WINDOW, EVERY, P_MAX, TV_MIN = 5, 200, 50, 1e-4, 0.20


def reference(scores: list[float], bins: int = BINS) -> dict:
    xs = sorted(scores)
    edges = sorted({xs[int(len(xs) * k / bins)] for k in range(1, bins)}) if xs else []
    counts = [0] * (len(edges) + 1)
    for x in xs:
        counts[sum(x > e for e in edges)] += 1
    return {"edges": edges, "probs": [c / max(1, len(xs)) for c in counts], "n": len(xs)}


def shifted(window, edges: list[float], probs: list[float], p_max: float = P_MAX,
            tv_min: float = TV_MIN) -> tuple[bool, float, float]:
    """(shifted?, p-value, total variation) of a score window against the reference."""
    from scipy.stats import chi2

    counts = [0] * len(probs)
    for x in window:
        counts[sum(x > e for e in edges)] += 1
    n = len(window)
    tv = 0.5 * sum(abs(c / n - q) for c, q in zip(counts, probs, strict=True))
    stat = sum((o - n * q) ** 2 / (n * q) for o, q in zip(counts, probs, strict=True) if q > 0)
    p = float(chi2.sf(stat, max(1, len(probs) - 1)))
    return (p < p_max and tv >= tv_min), p, tv


class TrafficMixMonitor:
    """Live per-family score windows; `observe` returns True once when a family drifts."""

    def __init__(self, refs: dict[str, dict]) -> None:
        self.refs = {f: r for f, r in refs.items() if r.get("n", 0) >= 50}
        self.win: dict[str, deque] = {}
        self.seen: dict[str, int] = {}
        self.flagged: set[str] = set()
        self.lock = threading.Lock()

    def observe(self, family: str, score: float) -> tuple[bool, float, float] | None:
        ref = self.refs.get(family)
        if ref is None or family in self.flagged:
            return None
        with self.lock:
            w = self.win.setdefault(family, deque(maxlen=WINDOW))
            w.append(score)
            self.seen[family] = self.seen.get(family, 0) + 1
            if len(w) < WINDOW or self.seen[family] % EVERY:
                return None
            hit = shifted(list(w), ref["edges"], ref["probs"])
            if hit[0]:
                self.flagged.add(family)
            return hit
