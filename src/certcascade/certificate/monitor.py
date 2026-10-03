"""N5 monitoring: targeted audits + e-process alarms (docs/03 N5 mechanisms 2e/2f/6, docs/08 §7).

E-process per CERTIFIED cell for H0: E[ℓ] <= ε (the certificate still holds), on AUDITED
delivered losses ℓ_i in {0, 1} (G-rel: delivered wrong while the reference is right):
    K_n = Π (1 + λ_i (ℓ_i - ε)),   λ_i ∈ [0, 1/ε) predictable (depends on ℓ_1..ℓ_{i-1}).
Under H0 each factor has mean <= 1, so K is a nonnegative supermartingale and, by Ville,
P(∃n: K_n >= 1/α) <= α: the false-alarm rate is bounded at every time, however long we
watch. An alarm revokes the cell (change event `eprocess`) and fail-safe routing takes over.
λ_i is a clipped plug-in (Kelly-style) bet on the running audited mean; it bets 0 while the
evidence says the risk is below ε, so a healthy cell's K stays near 1.

Audit allocation (gets around the "Cheap Verifiers" conservation law): audits are EXOGENOUS
labels (ground truth in evaluations, the strongest executor as reference online), never the
in-loop verifier. Rate per cell ∝ traffic share x uncertainty (risk-interval width + verifier
blind-spot interval width) x severity, normalized to the budget `audit_rate`. A label-free
drift signal (running verify-fail / escalation rate far from its first window) multiplies the
cell's audit rate; it never revokes on its own.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from certcascade.calibration.bounds import clopper_pearson_lcb, clopper_pearson_ucb
from certcascade.core.ids import now_iso, sha
from certcascade.storage.db import Database

LAMBDA_CAP = 0.5  # λ <= LAMBDA_CAP / ε  (strictly inside [0, 1/ε))
DRIFT_WINDOW = 50
DRIFT_Z = 3.0
DRIFT_BOOST = 4.0


@dataclass
class MonitorState:
    cell_id: str
    epoch: int
    log_k: float = 0.0
    n: int = 0
    losses: int = 0
    alarmed: bool = False
    seen: int = 0  # requests served by the cell (traffic)
    fails: int = 0  # label-free signal: verify-fail / escalation events
    base_n: int = 0
    base_fails: int = 0


def bet(state: MonitorState, epsilon: float) -> float:
    """Predictable λ from past audits only: bet against H0 when the running mean > ε."""
    m = (state.losses + epsilon) / (state.n + 1)  # shrunk toward ε (one pseudo-audit)
    if m <= epsilon:
        return 0.0
    lam = (m - epsilon) / max(1e-9, m * (1 - m))
    return min(LAMBDA_CAP / epsilon, max(0.0, lam))


def update(state: MonitorState, loss: int, epsilon: float, alpha: float) -> bool:
    """Add one audited loss; return True when the e-process crosses 1/α (alarm)."""
    lam = bet(state, epsilon)
    state.log_k += math.log1p(lam * (loss - epsilon))
    state.n += 1
    state.losses += int(loss)
    if not state.alarmed and state.log_k >= math.log(1 / alpha):
        state.alarmed = True
        return True
    return False


def drift_z(state: MonitorState) -> float:
    """z-score of the recent fail rate vs the first window (label-free; audit trigger)."""
    if state.base_n < DRIFT_WINDOW or state.seen - state.base_n < DRIFT_WINDOW:
        return 0.0
    p0 = (state.base_fails + 1) / (state.base_n + 2)
    n1 = state.seen - state.base_n
    p1 = (state.fails - state.base_fails) / n1
    return (p1 - p0) / math.sqrt(p0 * (1 - p0) / n1)


class Monitor:
    def __init__(self, db: Database, epsilon: float, alpha: float = 0.05,
                 audit_rate: float = 0.05, targeted: bool = True) -> None:
        self.db = db
        self.epsilon = epsilon
        self.alpha = alpha
        self.audit_rate = audit_rate
        self.targeted = targeted

    # ------------------------------------------------------------ persistence
    def load(self, cell_id: str, epoch: int) -> MonitorState:
        rows = self.db.query("SELECT * FROM monitors WHERE cell_id=? AND epoch=?",
                             (cell_id, epoch))
        if not rows:
            return MonitorState(cell_id, epoch)
        r = rows[0]
        return MonitorState(cell_id, epoch, r["log_k"], r["n"], r["losses"], bool(r["alarmed"]),
                            r["seen"], r["fails"], r["base_n"], r["base_fails"])

    def save(self, s: MonitorState) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO monitors VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (s.cell_id, s.epoch, s.log_k, s.n, s.losses, int(s.alarmed), s.seen, s.fails,
             s.base_n, s.base_fails, now_iso()))

    # ------------------------------------------------------------ decisions
    def observe(self, cell_id: str, epoch: int, failed_check: bool) -> MonitorState:
        """Count traffic and the label-free signal for a served request."""
        s = self.load(cell_id, epoch)
        s.seen += 1
        s.fails += int(failed_check)
        if s.base_n < DRIFT_WINDOW:
            s.base_n += 1
            s.base_fails += int(failed_check)
        self.save(s)
        return s

    def audit_probability(self, s: MonitorState, cell_n: int, cell_k: int,
                          beta_width: float = 0.0, severity: float = 0.1,
                          traffic_share: float = 1.0) -> float:
        if not self.targeted:
            return self.audit_rate
        width = (clopper_pearson_ucb(cell_k, cell_n, 0.05)
                 - clopper_pearson_lcb(cell_k, cell_n, 0.05)) if cell_n else 1.0
        weight = (width + beta_width) * (0.5 + severity) * (0.5 + traffic_share)
        boost = DRIFT_BOOST if abs(drift_z(s)) > DRIFT_Z else 1.0
        # Normalized so a typical cell (width ~0.06, severity 0.1, share ~0.3) gets audit_rate.
        return min(1.0, self.audit_rate * boost * weight / 0.06 / 0.6 / 0.8)

    def should_audit(self, query_id: str, p: float) -> bool:
        return random.Random(int(sha(f"audit|{query_id}", 16), 16)).random() < p

    def record_audit(self, s: MonitorState, query_id: str, loss: int, labeler: str,
                     cost: float, reason: str, epsilon: float | None = None) -> bool:
        alarm = update(s, loss, epsilon if epsilon is not None else self.epsilon, self.alpha)
        self.save(s)
        self.db.execute("INSERT INTO audits (ts, cell_id, query_id, label, labeler, cost_usd, "
                        "reason) VALUES (?,?,?,?,?,?,?)",
                        (now_iso(), s.cell_id, query_id, int(loss), labeler, cost, reason))
        return alarm
