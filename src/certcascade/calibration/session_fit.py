"""N2 calibration: certify session-level risk over a grid of hysteresis parameters
(docs/03 N2, docs/08 §6).

Units are SESSIONS (turns within a session are dependent). Per-session loss
    ℓ_S = (1/T) Σ_t 1[delivered answer at turn t wrong AND strong-only answer right]
is in [0, 1]; H0: E[ℓ_S] > ε is tested with the bounded-loss p-value (HB + WSR, bounds.py).
Candidates (α, γ, pinned) are ordered by estimated risk on TRAIN sessions (D-041 style),
fixed-sequence tested on CALIBRATION sessions at δ_session, and the cheapest certified one
(cost includes switch costs) is chosen. If none is certified, sessions fall back to the
strongest executor after their first turn (always zero excess under G-rel).

Turn mechanics come from the shared `session_step` and the N1 `simulate` (so verification
and escalation inside a turn are replayed too). A switch changes who sees the history:
  - cache loss: the history is re-sent without the cached-input discount;
  - handoff drift: with probability drift(prev -> new) the answer after a switch is spoiled.
Drift is MEASURED from a switch matrix on real multi-turn data; on mocks it is a SYNTHETIC
parameter of the world (SessionWorld).
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from certcascade.calibration.bounds import bounded_p_value
from certcascade.calibration.fit import CalPoint, simulate
from certcascade.calibration.ltt import fixed_sequence
from certcascade.core.ids import sha
from certcascade.router.policy import TaskPolicy
from certcascade.router.session import SessionParams, SessionState, session_step

ALPHAS = (1.0, 0.7, 0.5)
GAMMAS = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0)


@dataclass
class SessionWorld:
    """Prices for history tokens and the handoff drift model."""
    input_price: dict[str, float]  # $/token, uncached
    cached_price: dict[str, float]  # $/token, cached
    order: list[str]  # executors cheap -> strong
    drift_down: float = 0.0  # P(answer spoiled) after switching to a weaker executor
    drift_up: float = 0.0  # ... after switching to a stronger executor
    measured: bool = False  # True when drift comes from a real switch matrix

    def drift(self, prev: str, new: str) -> float:
        if prev == new:
            return 0.0
        return self.drift_down if self.order.index(new) < self.order.index(prev) \
            else self.drift_up


@dataclass
class Session:
    sid: str
    turns: list[CalPoint]
    tokens: list[int]  # history tokens each turn adds (question + answer, estimate)


@dataclass
class SessionOutcome:
    loss: float  # ℓ_S
    cost: float
    switches: int
    turn_losses: list[int]


@dataclass
class SessionPolicy:
    params: SessionParams
    certified: bool = False
    fallback_strongest: bool = False
    n: int = 0
    mean_loss: float = 0.0
    p_value: float = 1.0
    epsilon: float = 0.0
    delta: float = 0.0
    note: str = ""
    drift: dict = field(default_factory=dict)

    def to_meta(self) -> dict:
        d = self.params.as_dict()
        d.update(certified=self.certified, fallback_strongest=self.fallback_strongest,
                 n=self.n, mean_loss=self.mean_loss, p_value=self.p_value,
                 epsilon=self.epsilon, delta=self.delta, note=self.note, drift=self.drift)
        return d


def build_sessions(points: Sequence[CalPoint], tokens: dict[str, int], seed: int,
                   min_turns: int = 3, max_turns: int = 7, noise: float = 1.5,
                   tag: str = "") -> list[Session]:
    """Group single-turn items into synthetic conversations with CORRELATED difficulty:
    each session picks an anchor score, then takes unused items of the same task family
    whose score is closest to anchor + noise (real conversations drift, but slowly)."""
    rng = random.Random(seed)
    by_task: dict[str, list[CalPoint]] = {}
    for p in points:
        by_task.setdefault(p.task_type, []).append(p)
    out: list[Session] = []
    for task in sorted(by_task):
        pool = sorted(by_task[task], key=lambda p: p.item_id)
        rng.shuffle(pool)
        while len(pool) >= min_turns:
            t = min(len(pool), rng.randint(min_turns, max_turns))
            anchor = rng.uniform(0, 10)
            turns = []
            for _ in range(t):
                target = anchor + rng.gauss(0, noise)
                j = min(range(len(pool)), key=lambda i: abs(pool[i].score - target))
                turns.append(pool.pop(j))
                anchor = 0.7 * anchor + 0.3 * turns[-1].score
            out.append(Session(f"{tag}{task}-{len(out)}", turns,
                               [tokens.get(p.item_id, 200) for p in turns]))
    return out


def replay_session(s: Session, policies: dict[str, TaskPolicy], params: SessionParams,
                   world: SessionWorld) -> SessionOutcome:
    state = SessionState()
    prev: str | None = None
    hist = 0
    cost = 0.0
    switches = 0
    losses: list[int] = []
    strong = world.order[-1]
    for t, (p, tok) in enumerate(zip(s.turns, s.tokens, strict=True)):
        tp = policies[p.task_type]
        idx, state, _ = session_step(tp, state, p.score, p.uncertainty, params)
        o = simulate(p, tp, idx)
        ex, c = o.executor, o.cost
        correct = p.correct[ex]
        if prev is not None and ex != prev:
            switches += 1
            u = int(sha(f"drift|{s.sid}|{t}|{prev}|{ex}"), 16) % 10**8 / 10**8
            if u < world.drift(prev, ex):
                correct = 0
        hist_price = world.cached_price[ex] if ex == prev else world.input_price[ex]
        cost += c + hist * hist_price
        losses.append(int(not correct and p.correct[strong]))
        hist += tok
        prev = ex
    return SessionOutcome(sum(losses) / len(losses), cost, switches, losses)


def candidates() -> list[SessionParams]:
    out = [SessionParams(alpha=a, gamma_up=g, gamma_down=g) for a in ALPHAS for g in GAMMAS]
    out.append(SessionParams(pinned=True))
    return out


def evaluate_params(sessions: Sequence[Session], policies: dict[str, TaskPolicy],
                    params: SessionParams, world: SessionWorld
                    ) -> tuple[list[float], float, float]:
    """(per-session losses, mean cost per session, switches per session)."""
    outs = [replay_session(s, policies, params, world) for s in sessions]
    n = max(1, len(outs))
    return ([o.loss for o in outs], sum(o.cost for o in outs) / n,
            sum(o.switches for o in outs) / n)


def calibrate_sessions(train: Sequence[Session], cal: Sequence[Session],
                       policies: dict[str, TaskPolicy], world: SessionWorld,
                       epsilon: float, delta: float, hysteresis: bool = True) -> SessionPolicy:
    cands = candidates() if hysteresis else [SessionParams(alpha=a) for a in ALPHAS]
    tr = {c: evaluate_params(train, policies, c, world) for c in cands}
    order = sorted(cands, key=lambda c: (sum(tr[c][0]) / max(1, len(tr[c][0])), -tr[c][1],
                                         str(c)))
    cache: dict[SessionParams, tuple[list[float], float]] = {}

    def p_of(c: SessionParams) -> float:
        losses, cost, _ = evaluate_params(cal, policies, c, world)
        cache[c] = (losses, cost)
        return bounded_p_value(losses, epsilon, delta)

    res = fixed_sequence(order, p_of, delta)
    drift = {"down": world.drift_down, "up": world.drift_up, "measured": world.measured}
    if res.certified:
        best = min(res.certified, key=lambda c: (cache[c][1], str(c)))
        losses = cache[best][0]
        return SessionPolicy(best, True, False, len(losses), sum(losses) / max(1, len(losses)),
                             bounded_p_value(losses, epsilon, delta), epsilon, delta,
                             f"{len(res.certified)} of {len(order)} candidates certified", drift)
    fb = SessionParams(fallback_strongest=True)
    losses, _, _ = evaluate_params(cal, policies, fb, world)
    return SessionPolicy(fb, False, True, len(losses),
                         sum(losses) / max(1, len(losses)), 1.0, epsilon, delta,
                         "no candidate certified: strongest after turn 1", drift)
