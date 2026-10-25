"""N5 stream experiments E1-E4, E6 on the MOCK world (docs/03 N5, docs/11 E1-E6).

A stream of T queries (validation + audit items, sampled with replacement; the test split
stays frozen) runs through the calibrated policy. At step `t_change` one event happens:
  E1  announced model update (mid tier much worse; the fingerprint changes)
  E2  announced small update (mid tier slightly different: carry-over should be cheap)
  E3  verifier swap (a paired verifier's blind spot grows; its config fingerprint changes)
  E4  traffic drift (the stream shifts to the hardest 25% of items; nothing is announced)
  E4h harsh traffic drift (hardest 8%): a drift large enough to break eps (D-101)
  E6  silent substitution (small tier much worse; same name and metadata fingerprint)
  E6m silent substitution of the MID tier (it carries most traffic): a harmful silent change
Methods:
  static      calibrate once, never revoke (what conformal cascades do today)
  N5          metadata check every step (announced changes), behavioral probe every
              `probe_every` steps, audits + e-process on certified cells; revoked cells
              fail safe to the cheapest certified cell above; recertification by replay +
              carry-over after `recert_delay` steps (labels = flip set)
  N5-full     same detection and fail-safe, but recertification relabels everything
              (labels = whole calibration set): the oracle-cost baseline for Proposition C
  N5-eproc    no fingerprints (n5.fingerprint=false ablation): only audits + e-process can
              notice a change; measures silent-change detection delay
All methods see the SAME query stream (separate RNGs for traffic and audits); probes run
every `probe_every` steps at an offset not aligned with the change.
Correctness and verifier verdicts come from the live mock executors/verifiers (the same
seeds as the label matrix), so a changed component really changes answers. Everything here
is SYNTHETIC: it tests the mechanism, not real models.
"""

from __future__ import annotations

import copy
import os
import random
from collections import deque
from dataclasses import dataclass, field

from certcascade.calibration.fit import CalPoint, calibrate, simulate
from certcascade.certificate import traffic_mix
from certcascade.certificate.fingerprint import probe
from certcascade.certificate.monitor import MonitorState, update
from certcascade.config.schema import MockParams
from certcascade.core.types import ExecTask
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.grading import reference_response
from certcascade.evalkit.mock_difficulty import latent_difficulty
from certcascade.executors.mock import MockExecutor
from certcascade.pipeline.execution import execute_with_guard
from certcascade.router.policy import CalibratedPolicy, TaskPolicy
from certcascade.verifiers.mock import MockVerifier, mock_is_correct

EVENTS = ("E1", "E2", "E3", "E4", "E4h", "E6", "E6m")
DRIFT_FRAC = {"E4": 0.25, "E4h": 0.08}  # E4h: harsh drift to the hardest 8% (D-101)
# D-101 traffic-mix monitor (label-free covariate-shift detector, ablation flag): every
# MIX_EVERY steps a chi-square test compares each family's last MIX_WINDOW difficulty scores
# with the calibration scores (quantile bins); on p < MIX_P the family's non-strongest cells
# are revoked (fail-safe up). No labels are spent.
MIX_MONITOR = True
MIX_BINS, MIX_WINDOW, MIX_EVERY, MIX_P, MIX_TV = 5, 200, 50, 1e-4, 0.20  # TV: effect size


def _mix_reference(cal, pol) -> dict[str, tuple[list[float], list[float]]]:
    by: dict[str, list[float]] = {}
    for c in cal:
        by.setdefault(pol.for_task(c[1]).task_type, []).append(c[2])
    refs = {fam: traffic_mix.reference(xs, MIX_BINS) for fam, xs in by.items()}
    return {fam: (r["edges"], r["probs"]) for fam, r in refs.items()}


def _mix_shift(window, edges, probs) -> bool:
    return traffic_mix.shifted(list(window), edges, probs, MIX_P, MIX_TV)[0]


@dataclass
class World:
    executors: dict[str, MockExecutor]
    verifiers: dict[str, MockVerifier]
    agreement: dict[str, str] = field(default_factory=dict)  # verifier id -> partner
    price: dict[str, tuple[float, float]] = field(default_factory=dict)  # $/token in, out

    def point(self, it: Item, task_type: str, score: float, u: float) -> CalPoint:
        gold = reference_response(it)
        meta = {"answer": gold, "difficulty": latent_difficulty(it), "task_type": task_type}
        correct, cost, vpass, vcost, texts, tasks = {}, {}, {}, {}, {}, {}
        for eid, ex in self.executors.items():
            t = ExecTask(query_id=f"{it.id}|{eid}", messages=[], meta=meta)
            r, _ = execute_with_guard(ex, t)  # same truncation guard as the label matrix
            texts[eid], tasks[eid] = r, t
            correct[eid] = int(mock_is_correct(r.text, gold))
            pin, pout = self.price.get(eid, (0.0, 0.0))
            cost[eid] = (len(it.question) // 4) * pin + r.tokens_out * pout
        for eid in self.executors:
            vpass[eid] = {vid: int(v.verify(tasks[eid], texts[eid]).passed)
                          for vid, v in self.verifiers.items()}
            vcost[eid] = {vid: 0.0 for vid in self.verifiers}
            for vid, partner in self.agreement.items():
                if partner != eid:
                    vpass[eid][vid] = int(texts[eid].text == texts[partner].text)
                    vcost[eid][vid] = cost[partner]
        return CalPoint(it.id, task_type, score, u, correct, cost, vpass, vcost)


@dataclass
class StreamResult:
    event: str
    method: str
    steps: int
    t_change: int
    excess_before: float
    excess_after: float
    peak_window: float
    violating_windows: int
    windows_after: int
    detect_delay: int | None
    labels: int
    cost_ratio_after: float  # cost per query after the change vs the static method
    notes: str = ""


@dataclass
class _Run:
    losses: list[int] = field(default_factory=list)
    costs: list[float] = field(default_factory=list)


def _changed(event: str, world: World) -> tuple[World, str, bool]:
    """(new world, changed component, announced?)."""
    w = World(dict(world.executors), dict(world.verifiers), world.agreement, world.price)
    if event in ("E1", "E2", "E6", "E6m"):
        eid = "mock-small" if event == "E6" else "mock-mid"
        old = w.executors[eid]
        skill = {"E1": 0.55, "E2": 0.90, "E6": 0.35, "E6m": 0.30}[event]
        w.executors[eid] = MockExecutor(old.id, old.model,
                                        old.params.model_copy(update={"skill": skill}))
        return w, eid, event not in ("E6", "E6m")
    if event == "E3":
        vid = next(iter(w.verifiers))
        v = w.verifiers[vid]
        w.verifiers[vid] = MockVerifier(v.id, min(1.0, v.false_accept * 4), v.false_reject,
                                        {k: min(1.0, b * 4) for k, b in v.by_executor.items()},
                                        v.difficulty_corr)
        return w, f"verifier:{vid}", True
    return w, "traffic", False  # E4: nothing changes in the system


TRANSFER = True  # D-102 ablation flag (N6)
RECERT_STAGED = os.environ.get("CASCADE_RECERT_STAGED", "0") == "1"  # label budget: 1 family/step
N8_ORDER = os.environ.get("CASCADE_N8", "1") == "1"  # D-104 ablation flag (N8 priority order)


def _n6_kept(pol, world, live, cal, comp, pt, wid) -> set[str]:
    """N6 (D-102): families whose certificate survives the change with 0 labels: the
    worst case k_old + (calibration items whose outcome-relevant data for `comp` changed)
    still passes the family's exact test."""
    from certcascade.calibration.bounds import p_value

    kept = set()
    for f, ftp in pol.tasks.items():
        if ftp.pooled_into or not ftp.certified:
            continue
        if not any(comp in _deps(ftp, j) for j in range(len(ftp.executors))):
            continue
        d = 0
        for c in cal:
            if pol.for_task(c[1]).task_type != ftp.task_type:
                continue
            a, b = pt(world, c, 0), pt(live, c, wid)
            entry = ftp.route(a.score, a.uncertainty)[0]
            oa, ob = simulate(a, ftp, entry), simulate(b, ftp, entry)
            # label-free: the delivered answer changes only if the path ends elsewhere, or
            # it ends at the changed executor and that executor's answer changed (mock:
            # answer identity is represented by its graded outcome)
            d += oa.executor != ob.executor or (
                oa.executor == comp and a.correct.get(comp) != b.correct.get(comp))
        if p_value(ftp.k + d, ftp.n, ftp.epsilon) <= ftp.delta:
            kept.add(f)
    return kept


def _deps(tp: TaskPolicy, entry: int) -> set[str]:
    out, i, esc = {tp.executors[entry]}, entry, 0
    while (v := tp.verifier_for(i)) is not None:
        out.add(f"verifier:{v}")
        i, esc = tp.step_after_fail(i, esc)
        out.add(tp.executors[i])
    return out


def run_stream(policy: CalibratedPolicy, world: World, stream: list[tuple[Item, str, float, float]],
               cal: list[tuple[Item, str, float, float]], train_pts: list[CalPoint],
               event: str, method: str, t_change: int = 1000, steps: int = 4000,
               window: int = 200, audit_rate: float = 0.05, alpha: float = 0.05,
               recert_delay: int = 200, probe_every: int = 250, seed: int = 7) -> StreamResult:
    rng = random.Random(seed)  # traffic: identical for every method
    arng = random.Random(seed + 1)  # audits (separate, so methods see the same stream)
    eps = policy.meta["epsilon"]
    new_world, comp, announced = _changed(event, world)
    frac = DRIFT_FRAC.get(event, 0.25)
    n_hard = max(50, int(len(stream) * frac))
    hard = sorted(stream, key=lambda x: -latent_difficulty(x[0]))[:n_hard]
    pol = copy.deepcopy(policy)
    revoked: set[tuple[str, int]] = set()  # (family, entry index)
    monitors: dict[tuple[str, int], MonitorState] = {}
    run = _Run()
    detect_at = None
    recert_at = None
    labels = 0
    base_probe = {e: probe(x)[0] for e, x in world.executors.items()} if method != "static" \
        else {}
    cache: dict[tuple[str, int], CalPoint] = {}
    use_mix = MIX_MONITOR and method in ("N5", "N5-full")
    mix_ref = _mix_reference(cal, pol) if use_mix else {}
    mix_win: dict[str, deque] = {}
    mix_flagged: set[str] = set()
    mix_false = 0
    n6_kept: set[str] = set()
    lost: dict[str, float] = {}  # N8: money spent on fail-safe per family so far
    staged: list = []  # N8: (fresh policy, ordered families, flips per family)
    next_adopt = None

    def pt(w: World, entry: tuple[Item, str, float, float], wid: int) -> CalPoint:
        key = (entry[0].id, wid)
        if key not in cache:
            cache[key] = w.point(entry[0], entry[1], entry[2], entry[3])
        return cache[key]

    for t in range(steps):
        live = new_world if t >= t_change else world
        wid = 1 if t >= t_change else 0
        src = hard if (event in DRIFT_FRAC and t >= t_change) else stream
        item = src[rng.randrange(len(src))]
        p = pt(live, item, wid)
        tp = pol.for_task(p.task_type)
        fam = tp.task_type
        entry, _ = tp.route(p.score, p.uncertainty)
        if method != "static" and (fam, entry) in revoked:
            # fail-safe: cheapest certified entry above, else the strongest
            ups = [j for j in range(entry + 1, len(tp.executors)) if (fam, j) not in revoked]
            planned = entry
            entry = ups[0] if ups else len(tp.executors) - 1
            lost[fam] = lost.get(fam, 0.0) + max(
                0.0, p.cost[tp.executors[entry]] - p.cost[tp.executors[planned]])
        o = simulate(p, tp, entry)
        strongest = tp.executors[-1]
        loss = int(not p.correct[o.executor] and p.correct[strongest])
        run.losses.append(loss)
        run.costs.append(o.cost)
        if method == "static":
            continue
        # --- detection: announced fingerprint changes (checked every step, free)
        if t >= t_change and detect_at is None and method != "N5-eproc":
            fired = announced
            if not fired and comp in live.executors and t % probe_every == probe_every // 3:
                fired = probe(live.executors[comp])[0] != base_probe[comp]
            if fired:
                detect_at = t
                kept = (_n6_kept(pol, world, live, cal, comp, pt, wid)
                        if TRANSFER and method == "N5" else set())
                n6_kept |= kept
                for f, ftp in pol.tasks.items():
                    if ftp.pooled_into or f in kept:
                        continue
                    for j in range(len(ftp.executors)):
                        if comp in _deps(ftp, j):
                            revoked.add((f, j))
                if any(comp in _deps(ftp, j) for f, ftp in pol.tasks.items()
                       if not ftp.pooled_into and f not in kept
                       for j in range(len(ftp.executors))):
                    recert_at = t + recert_delay
        # --- traffic-mix monitor (label-free; D-101)
        if use_mix and fam in mix_ref:
            w = mix_win.setdefault(fam, deque(maxlen=MIX_WINDOW))
            w.append(p.score)
            if t % MIX_EVERY == 0 and len(w) == MIX_WINDOW and fam not in mix_flagged \
                    and _mix_shift(w, *mix_ref[fam]):
                mix_flagged.add(fam)
                if t < t_change:
                    mix_false += 1
                for j in range(len(tp.executors) - 1):
                    revoked.add((fam, j))
                if detect_at is None and t >= t_change:
                    detect_at = t
        # --- audits + e-process on certified (non-revoked) cells
        if (fam, entry) not in revoked and o.executor != strongest and \
                arng.random() < audit_rate:
            st = monitors.setdefault((fam, entry), MonitorState(f"{fam}|{entry}", 1))
            if update(st, loss, eps, alpha):
                revoked.add((fam, entry))
                if detect_at is None and t >= t_change:
                    detect_at = t
                if recert_at is None:
                    recert_at = t + recert_delay
        # --- recertification: replay calibration on the live world, re-run the LTT
        if recert_at is not None and t == recert_at:
            old_cal = [pt(world, c, 0) for c in cal]
            new_cal = [pt(live, c, wid) for c in cal]
            changed_ex = comp if comp in live.executors else None
            if changed_ex:
                flips = sum(a.correct[changed_ex] != b.correct[changed_ex] or
                            a.vpass[changed_ex] != b.vpass[changed_ex]
                            for a, b in zip(old_cal, new_cal, strict=True))
            else:
                flips = sum(a.vpass != b.vpass for a, b in zip(old_cal, new_cal, strict=True))
            labels += len(new_cal) if method == "N5-full" else flips
            m = policy.meta
            fresh = calibrate(train_pts, new_cal, list(world.executors), eps, m["delta"],
                              m["guarantee"], m["margin"], 100, policy.estimator_version,
                              m.get("pairings") or {}, m.get("max_escalations", 2))
            if event in DRIFT_FRAC:
                fresh = pol  # nothing to replay: drift is in the traffic, keep audited state
            if RECERT_STAGED and event not in DRIFT_FRAC and method != "N5-full":
                # N8 (D-104): a limited label budget recertifies one family per interval
                labels -= flips  # charged per family when it is adopted
                fams = sorted({f for f, _ in revoked})
                fl = {f: sum(1 for c, a, b in zip(cal, old_cal, new_cal, strict=True)
                             if pol.for_task(c[1]).task_type == f and (
                                 a.correct != b.correct or a.vpass != b.vpass)) for f in fams}
                if N8_ORDER:  # most money recovered per label first
                    fams.sort(key=lambda f: -lost.get(f, 0.0) / max(1, fl[f]))
                staged = [fresh, fams, fl]
                next_adopt = t
            else:
                pol = fresh
                revoked = {r for r in revoked if event in DRIFT_FRAC}
            monitors.clear()
            recert_at = None
        if staged and next_adopt is not None and t >= next_adopt and staged[1]:
            f = staged[1].pop(0)
            pol.tasks[f] = staged[0].tasks[f]
            revoked = {r for r in revoked if r[0] != f}
            labels += staged[2][f]
            next_adopt = t + recert_delay

    def mean(xs):
        return sum(xs) / max(1, len(xs))

    after = run.losses[t_change:]
    wins = [mean(after[i:i + window]) for i in range(0, len(after) - window + 1, window)]
    pre = [mean(run.losses[i:i + window]) for i in range(0, t_change - window + 1, window)]
    return StreamResult(event, method, steps, t_change, mean(run.losses[:t_change]),
                        mean(after), max(wins) if wins else 0.0,
                        sum(w > eps for w in wins), len(wins),
                        None if detect_at is None else detect_at - t_change, labels,
                        mean(run.costs[t_change:]),
                        f"pre-change windows > eps: {sum(w > eps for w in pre)}/{len(pre)}"
                        + (f"; mix false alarms: {mix_false}" if use_mix else "")
                        + (f"; N6 kept: {','.join(sorted(n6_kept))}" if n6_kept else ""))


def format_stream(rows: list[StreamResult], eps: float) -> str:
    base = {(r.event): r.cost_ratio_after for r in rows if r.method == "static"}
    lines = [f"N5 stream experiments (MOCK world, SYNTHETIC events; eps={eps}; window 200)",
             "| Event | Method | excess before | excess after | peak window | windows > eps | "
             "detection delay | labels | cost after vs static | noise floor |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        cr = r.cost_ratio_after / base[r.event] if base.get(r.event) else 1.0
        lines.append(f"| {r.event} | {r.method} | {r.excess_before:.1%} | {r.excess_after:.1%} | "
                     f"{r.peak_window:.1%} | {r.violating_windows}/{r.windows_after} | "
                     f"{'-' if r.detect_delay is None else r.detect_delay} | {r.labels} | "
                     f"{cr:.2f} | {r.notes} |")
    return "\n".join(lines)


def mock_world(cfg) -> World:
    ex = {sm.id: MockExecutor(sm.id, sm.model, sm.mock or MockParams())
          for _, sm in cfg.models.all_submodels()}
    vs = {v.id: MockVerifier(v.id, v.false_accept, v.false_reject, v.false_accept_by_executor,
                             v.difficulty_corr)
          for v in cfg.verifiers.verifiers if v.kind == "mock"}
    agree = {v.id: v.executor for v in cfg.verifiers.verifiers if v.kind == "agreement"}
    price = {e: (cfg.prices.models[e].input_per_mtok / 1e6,
                 cfg.prices.models[e].output_per_mtok / 1e6) for e in ex}
    return World(ex, vs, agree, price)
