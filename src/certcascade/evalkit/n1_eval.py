"""X-N1 evaluation (P4): does verifier-aware, end-to-end certification hold where simpler
verifier-gated cascades fail? (docs/03 N1 experiment, docs/11 §8)

Methods (all replayed exactly from the label + verifier matrices):
  A            strong-only
  D-lite       certified routing, no verification (P2)
  naive        verifier-gated cascade: start at the cheapest executor, accept on pass,
               escalate on fail (fixed pairing from verifiers.yaml); NO certificate
  global-beta  PriceCheck-style: β/φ pooled over generator tiers, risk PREDICTED by composing
               them under independence; cheapest candidate whose predicted risk <= ε
  N1           tier-conditional pairing + end-to-end LTT certification (no independence)
  RACER-style  LTT risk control over the RouteLLM-BERT router score (D-119, lit_baselines)
  CRC          conformal risk control in expectation over D-lite's candidates (D-119)
Metrics on held-out data: excess error vs strong-only (G-rel), accuracy, $/1k queries,
escalation rate, and the SILENT-FAILURE rate = delivered answers that are wrong although a
verifier passed them (the failure mode "Cheap Verifiers" shows a cascade cannot see).
Validity: R re-splits of calibration ∪ validation; per method, the share of re-splits with
realized excess > ε (raw) and with Clopper–Pearson LCB > ε (significant).
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from certcascade.calibration.audits import audit
from certcascade.calibration.bounds import clopper_pearson_lcb
from certcascade.calibration.fit import (
    CalPoint,
    calibrate,
    candidate_cuts,
    families_for,
    simulate,
)
from certcascade.calibration.n1 import attach_verdicts, family_of, pairings_for, records
from certcascade.core.flags import Flags
from certcascade.estimator import DifficultyEstimator
from certcascade.evalkit.calibrate_run import to_points
from certcascade.evalkit.lit_baselines import crc_policy, racer_policy
from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
from certcascade.router.policy import CalibratedPolicy, TaskPolicy
from certcascade.runtime import Runtime
from certcascade.verifiers import verifier_family

METHODS = ("A", "D-lite", "naive", "global-beta", "N1", "RACER-style", "CRC")


@dataclass
class MethodRow:
    method: str
    n: int
    acc: float
    excess: float
    usd_per_1k: float
    escalation_rate: float
    silent_failure: float
    verified_share: float


@dataclass
class N1Report:
    epsilon: float
    delta: float
    rows: list[MethodRow]
    raw: dict[str, int] = field(default_factory=dict)
    significant: dict[str, int] = field(default_factory=dict)
    resplits: int = 0
    excess: dict[str, list[float]] = field(default_factory=dict)
    cost_ratio: dict[str, list[float]] = field(default_factory=dict)
    beta_table: list[tuple] = field(default_factory=list)
    pairings: dict = field(default_factory=dict)
    global_pairings: dict = field(default_factory=dict)
    split: str = "validation"  # evaluation split ("test" only for the final run, D-108)
    unavailable: dict[str, str] = field(default_factory=dict)  # method -> why N/A (D-114)


# ----------------------------------------------------------------- policies per method
def naive_policy(fam: str, executors: list[str], fixed: dict[str, str],
                 max_esc: int) -> TaskPolicy:
    return TaskPolicy(fam, executors, [10.0] * (len(executors) - 1), margin=False,
                      verify=True, pairing={e: v for e, v in fixed.items()
                                            if e in executors[:-1]},
                      max_escalations=max_esc, note="naive (uncertified)")


def _expected_loss(p: CalPoint, pol: TaskPolicy, i: int, beta: dict[str, float],
                   phi: dict[str, float], esc: int = 0) -> float:
    """Expected G-rel loss from entry i if verifier outcomes depended only on correctness,
    with global (tier-pooled) β/φ: the composition N1 refuses to rely on."""
    strong = pol.executors[-1]
    ex = pol.executors[i]
    loss = float(not p.correct[ex] and p.correct[strong])
    vid = pol.verifier_for(i)
    if vid is None:
        return loss
    q = beta.get(vid, 1.0) if not p.correct[ex] else 1.0 - phi.get(vid, 0.0)
    nxt, esc2 = pol.step_after_fail(i, esc)
    return q * loss + (1.0 - q) * _expected_loss(p, pol, nxt, beta, phi, esc2)


def composed_risk(points: Sequence[CalPoint], pol: TaskPolicy,
                  beta: dict[str, float], phi: dict[str, float]) -> float:
    total = sum(_expected_loss(p, pol, pol.route(p.score, p.uncertainty)[0], beta, phi)
                for p in points)
    return total / len(points) if points else 0.0


def global_beta_policy(cal: Sequence[CalPoint], fam: str, executors: list[str],
                       pairing: dict[str, str], beta: dict[str, float],
                       phi: dict[str, float], epsilon: float, max_esc: int,
                       margin: bool = True) -> TaskPolicy:
    """Cheapest candidate whose COMPOSED (predicted) risk on calibration is <= ε. Outcomes
    depend only on the entry executor, so they are precomputed per (item, entry, mode)."""
    E = len(executors)
    modes = [False, True] if pairing else [False]
    tmpl = {m: TaskPolicy(fam, executors, [0.0] * (E - 1), verify=m,
                          pairing=pairing if m else {}, max_escalations=max_esc)
            for m in modes}
    pre = {m: [[(_expected_loss(p, tmpl[m], i, beta, phi), simulate(p, tmpl[m], i).cost)
                for i in range(E)] for p in cal] for m in modes}
    best: tuple[float, TaskPolicy] | None = None
    n = max(1, len(cal))
    for cuts in candidate_cuts(E):
        probe = TaskPolicy(fam, executors, list(cuts), margin=margin)
        entries = [probe.route(p.score, p.uncertainty)[0] for p in cal]
        for m in modes:
            risk = sum(pre[m][j][i][0] for j, i in enumerate(entries)) / n
            if risk > epsilon:
                continue
            cost = sum(pre[m][j][i][1] for j, i in enumerate(entries)) / n
            if best is None or cost < best[0]:
                best = (cost, TaskPolicy(fam, executors, list(cuts), margin=margin,
                                         epsilon=epsilon, verify=m,
                                         pairing=pairing if m else {},
                                         max_escalations=max_esc))
    if best is None:
        return TaskPolicy(fam, executors, [0.0] * (E - 1), epsilon=epsilon)
    best[1].note = "global-beta (composed, predicted risk <= eps)"
    return best[1]


def global_rates(audit_pts: Sequence[CalPoint], families: dict[str, list[str]],
                 executors: list[str]) -> dict[str, tuple[dict[str, float], dict[str, float]]]:
    """{family: (β_UCB per verifier, φ per verifier)} pooled over generator tiers."""
    cells = audit(records(audit_pts, families, executors), pooled=True, by_band=False)
    out: dict[str, tuple[dict[str, float], dict[str, float]]] = {}
    for (fam, _, v, _), c in cells.items():
        b, f = out.setdefault(fam, ({}, {}))
        b[v], f[v] = c.beta_ucb, c.phi
    return out


# ----------------------------------------------------------------- replay
def replay(points: Sequence[CalPoint], pick, executors: list[str], method: str) -> MethodRow:
    strong = executors[-1]
    n = len(points)
    acc = exc = cost = esc = silent = verified = 0.0
    for p in points:
        pol = pick(p)
        if pol is None:
            ex, c, e, vp = strong, p.cost[strong], 0, False
        elif hasattr(pol, "deliver"):  # two-model score router (RACER-style)
            (ex, c), e, vp = pol.deliver(p), 0, False
        else:
            o = simulate(p, pol)
            ex, c, e, vp = o.executor, o.cost, o.escalations, o.verified_pass
        acc += p.correct[ex]
        exc += (not p.correct[ex]) and p.correct[strong]
        cost += c
        esc += e > 0
        silent += vp and not p.correct[ex]
        verified += vp
    return MethodRow(method, n, acc / n, exc / n, cost / n * 1000, esc / n, silent / n,
                     verified / n)


def _pickers(policies: dict[str, dict[str, TaskPolicy]], fam_of: dict[str, str]):
    out = {}
    for m, by_fam in policies.items():
        out[m] = (lambda p, b=by_fam: b.get(fam_of.get(p.task_type, "")))
    return out


def router_scores(rt: Runtime, ex: list[str]) -> dict[str, float]:
    """RouteLLM-BERT strong-win scores for every labelled item (local CPU, cached)."""
    from certcascade.evalkit.routellm_b import score_items

    items = [li.item for li in load_matrix(
        rt.db, ["train", "calibration", "audit", "validation", "test"], ex, fill=frozenset(ex))]
    return {k: v["score"] for k, v in score_items(items).items()}


# ----------------------------------------------------------------- main entry
def evaluate_n1(rt: Runtime, est: DifficultyEstimator, policy: CalibratedPolicy,
                resplits: int = 20, seed: int = 20261002,
                eval_split: str = "validation") -> N1Report:
    cfg = rt.cfg
    ex = executor_order(cfg)
    eps, dlt = policy.meta["epsilon"], policy.meta["delta"]
    max_esc = cfg.policy.max_escalations
    vm = load_verifier_matrix(rt.db)
    if not vm:
        raise RuntimeError("no verifier labels: run `cascade verify-labels` first")

    def pts(splits: list[str], fill: frozenset[str] = frozenset()) -> list[CalPoint]:
        out = to_points(est, load_matrix(rt.db, splits, ex, fill=fill))
        attach_verdicts(out, vm)
        return out

    # D-114: on the frozen test an executor can have no labels at all (t2a's provider down);
    # it is filled as unavailable and every method that could route to it is reported N/A
    missing = frozenset() if eval_split != "test" else frozenset(
        e for e in ex if not rt.db.query(
            "SELECT 1 FROM labels WHERE split='test' AND executor_id=? LIMIT 1", (e,)))
    train, cal, val, aud = pts(["train"]), pts(["calibration"]), pts([eval_split], missing), \
        pts(["audit"])
    families = families_for(cal)
    fam_of = family_of(families)
    exec_family = {sm.id: sm.family for _, sm in cfg.models.all_submodels()}
    ver_family = {v.id: verifier_family(cfg, v.id) for v in cfg.verifiers.verifiers}
    flags_on = Flags({"n1.pairing": True, "n1.tier_conditional": True})
    flags_glob = Flags({"n1.pairing": True, "n1.tier_conditional": False})
    pair_n1 = pairings_for(aud, families, ex, eps, flags_on, cfg.verifiers.pairing,
                           exec_family, ver_family)
    pair_glob = pairings_for(aud, families, ex, eps, flags_glob, cfg.verifiers.pairing,
                             exec_family, ver_family)
    rates = global_rates(aud, families, ex)
    scores = router_scores(rt, ex)

    def fit_all(cal_pts: list[CalPoint]) -> dict[str, dict[str, TaskPolicy]]:
        d_lite = calibrate(train, cal_pts, ex, eps, dlt, policy.meta["guarantee"],
                           policy.meta["margin"], 100, est.version)
        n1 = calibrate(train, cal_pts, ex, eps, dlt, policy.meta["guarantee"],
                       policy.meta["margin"], 100, est.version, pair_n1, max_esc)
        out: dict[str, dict[str, TaskPolicy]] = {m: {} for m in METHODS}
        for fam, members in families.items():
            fam_cal = [p for p in cal_pts if p.task_type in members]
            out["A"][fam] = None  # strong-only
            # A re-split can pool families differently (pooling depends on the calibration
            # size), so a family may be missing from a refit: serve it strong-only, the
            # conservative fallback the router itself uses for uncalibrated families.
            out["D-lite"][fam] = d_lite.tasks.get(fam)
            out["N1"][fam] = n1.tasks.get(fam)
            out["naive"][fam] = naive_policy(fam, ex, cfg.verifiers.pairing, max_esc)
            b, f = rates.get(fam, ({}, {}))
            out["global-beta"][fam] = global_beta_policy(
                fam_cal, fam, ex, pair_glob.get(fam, {}), b, f, eps, max_esc,
                policy.meta["margin"])
            # literature baselines use the same per-family ladder as N1 (same models)
            ladder = n1.meta["ladders"].get(fam, ex)
            fam_tr = [p for p in train if p.task_type in members]
            out["RACER-style"][fam] = racer_policy(fam_tr, fam_cal, ladder, scores, eps,
                                                   n1.meta["delta_per_family"])
            out["CRC"][fam] = crc_policy(fam_cal, fam, ladder, eps, policy.meta["margin"])
        return out

    pols = fit_all(cal)
    pick = _pickers(pols, fam_of)
    na: dict[str, str] = {}
    if missing:
        test_fams = {fam_of.get(p.task_type, "") for p in val}
        for m in METHODS:
            used = {e for f in test_fams for e in (pols[m].get(f).executors
                    if pols[m].get(f) else [ex[-1]])}
            if used & missing:
                na[m] = f"ladder uses {sorted(used & missing)} (no test labels)"
    rep = N1Report(eps, dlt, [replay(val, pick[m], ex, m) for m in METHODS if m not in na],
                   pairings=pair_n1, global_pairings=pair_glob, resplits=resplits,
                   unavailable=na)
    cells = audit(records(aud, families, ex), by_band=False)
    rep.beta_table = sorted((c.family, c.verifier, c.executor, c.n_wrong, c.beta, c.beta_ucb)
                            for c in cells.values())

    # Validity re-splits: refit every calibrated method on cal', judge it on test'.
    pool = cal + val
    rng = random.Random(seed)
    for m in METHODS:
        rep.raw[m] = rep.significant[m] = 0
    for _ in range(resplits):
        sh = pool[:]
        rng.shuffle(sh)
        c2, t2 = sh[:len(cal)], sh[len(cal):]
        pk = _pickers(fit_all(c2), fam_of)
        base = replay(t2, pk["A"], ex, "A").usd_per_1k
        for m in METHODS:
            violated = significant = False
            for fam, members in families.items():
                fp = [p for p in t2 if p.task_type in members]
                if not fp:
                    continue
                r = replay(fp, pk[m], ex, m)
                k = round(r.excess * len(fp))
                rep.excess.setdefault(f"{m}|{fam}", []).append(r.excess)
                violated |= r.excess > eps
                significant |= clopper_pearson_lcb(k, len(fp), 0.05) > eps
            rep.raw[m] += violated
            rep.significant[m] += significant
            row = replay(t2, pk[m], ex, m)
            rep.cost_ratio.setdefault(m, []).append(row.usd_per_1k / base if base else 1.0)
    return rep


def format_n1(rep: N1Report) -> str:
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    lines = [f"X-N1 replay on '{rep.split}' (eps={rep.epsilon}, delta={rep.delta}; G-rel)",
             "| Method | n | accuracy | excess vs strong | $/1k q | escalated | "
             "silent failures | verifier-accepted |", "|---|---|---|---|---|---|---|---|"]
    for r in rep.rows:
        lines.append(f"| {r.method} | {r.n} | {r.acc:.1%} | {r.excess:.1%} | "
                     f"{r.usd_per_1k:.4f} | {r.escalation_rate:.1%} | {r.silent_failure:.1%} | "
                     f"{r.verified_share:.1%} |")
    lines += ["", f"Validity over {rep.resplits} re-splits of calibration+validation "
                  "(any family; raw = realized excess > eps; significant = 95% LCB > eps):",
              "| Method | raw exceedances | significant violations | median cost vs strong |",
              "|---|---|---|---|"]
    for m, why in rep.unavailable.items():
        lines.insert(3, f"| {m} | N/A: {why} | | | | | | |")
    for m in METHODS:
        cr = rep.cost_ratio.get(m, [1.0])
        lines.append(f"| {m} | {rep.raw.get(m, 0)} | {rep.significant.get(m, 0)} | "
                     f"{med(cr):.2f} |")
    lines += ["", "Held-out excess per method|family (min / median / max): " + "; ".join(
        f"{k} {min(v):.1%}/{med(v):.1%}/{max(v):.1%}" for k, v in sorted(rep.excess.items())),
        "", f"N1 pairing (tier-conditional): {rep.pairings}",
        f"Global-beta pairing (pooled): {rep.global_pairings}", "",
        "Blind spot beta by generator (audit split; C4 asks whether it varies by tier):",
        "| family | verifier | executor | wrong n | beta | beta UCB |", "|---|---|---|---|---|---|"]
    for fam, v, e, n, b, u in rep.beta_table:
        lines.append(f"| {fam} | {v} | {e} | {n} | {b:.2f} | {u:.2f} |")
    return "\n".join(lines)
