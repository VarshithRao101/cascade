"""N5 change detection, part 2: the change bus (docs/03 N5 mechanisms 2-4, docs/08 §7).

Components and their fingerprints (cell deps use the same keys):
  <executor id>        "meta:…" identity (reported model name)
  <executor id>@meta   "meta:…" provider metadata (free check for announced changes)
  <executor id>@probe  "probe:<baseline id>" behavioral baseline (D-077); a probe whose
                       answers are improbable under the baseline starts a new baseline id,
                       which revokes the cells that recorded the old one
  verifier:<id>        hash of the verifier's configuration
  estimator, policy    versions of the calibrated artifacts
  template             prompt-template hash
A check compares the current fingerprint of every component with the value each live cell
recorded; a mismatch revokes exactly the dependent cells (localization) and records a change
event. Executor deps are compared like with like: a "probe:" dep is only checked by a probe.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from certcascade.certificate.fingerprint import (
    BASELINE_RUNS,
    PROBE_ALPHA,
    FingerprintStore,
    behavior_pvalue,
    metadata_fp,
    probe,
)
from certcascade.certificate.registry import SqliteCellRegistry
from certcascade.core.errors import CascadeError
from certcascade.core.ids import sha


@dataclass
class ChangeReport:
    checked: dict[str, str] = field(default_factory=dict)  # component -> current fp
    changed: dict[str, tuple[str, str]] = field(default_factory=dict)  # comp -> (old, new)
    revoked: dict[str, list[str]] = field(default_factory=dict)  # comp -> cell ids


def component_fingerprints(pipeline, use_probes: bool = False,
                           store: FingerprintStore | None = None) -> dict[str, str]:
    """Current fingerprints of every component the pipeline depends on."""
    from certcascade.evalkit.prompts import TEMPLATE_HASH

    fps: dict[str, str] = {}
    for eid, ex in pipeline.executors.items():
        meta = metadata_fp(ex)
        fps[f"{eid}@meta"] = meta  # announced changes: always checked, free
        fps[eid] = meta
        if store is not None:
            store.record(eid, meta, "meta")
            if use_probes:
                try:
                    fps[f"{eid}@probe"] = probe_against_baseline(store, eid, ex)
                except CascadeError as e:  # outage or quota is not a model change: keep
                    print(f"probe skipped for {eid}: {str(e)[:120]}")  # the last baseline
                    if store.current_baseline(eid):
                        fps[f"{eid}@probe"] = store.current_baseline(eid)
                served = served_identity_change(store, eid, ex)
                if served is not None:  # D-113: the provider now serves another model name
                    fps[eid] = fps[f"{eid}@meta"] = served
            elif store.current_baseline(eid):
                fps[f"{eid}@probe"] = store.current_baseline(eid)
    for v in pipeline.cfg.verifiers.verifiers:
        fps[f"verifier:{v.id}"] = sha(v.model_dump_json(), 16)
    tb = getattr(pipeline, "tiebreaker", None)
    if tb is not None:  # D-089: a changed local voter revokes the cells that use it
        from certcascade.verifiers.tiebreak import PROMPT_HASH

        fps["tiebreak"] = sha(f"{metadata_fp(tb.executor)}|{PROMPT_HASH}", 16)
    d = pipeline._d_components()
    if d is not None:
        fps["estimator"] = d[0].version
        fps["policy"] = d[1].version
    fps["template"] = TEMPLATE_HASH
    return fps


def served_identity_change(store: FingerprintStore, eid: str, ex) -> str | None:
    """D-113 (real swap, D-112): after a live call, the executor's identity includes the model
    name the provider reported. The certificate was computed from the calibration labels, whose
    provenance records the identity that answered them; a served identity outside that set is
    a model change. Returns the new "meta:" fingerprint, or None (no call made, no
    calibration labels, or same identity)."""
    if not getattr(ex, "_reported", None):
        return None
    ref = {r[0] for r in store.db.query(
        "SELECT DISTINCT model_fingerprint FROM labels WHERE executor_id=? AND "
        "split='calibration'", (eid,))}
    fp = ex.fingerprint()
    if not ref or fp in ref:
        return None
    store.record(eid, "meta:" + fp, "served")
    return "meta:" + fp


def new_baseline(store: FingerprintStore, eid: str, ex, runs: int = BASELINE_RUNS) -> str:
    """Probe `runs` times and store them as a fresh behavioral baseline; returns its id."""
    answers = [probe(ex) for _ in range(runs)]
    bid = "probe:" + sha(eid + "|".join(a[0] for a in answers) + str(len(store.db.query(
        "SELECT 1 FROM probe_runs WHERE component=?", (eid,)))), 16)
    for fp, ans, _ in answers:
        store.record(eid, fp, "probe")  # exact hash kept for the audit trail
        store.record_run(eid, bid, ans)
    return bid


def probe_against_baseline(store: FingerprintStore, eid: str, ex) -> str:
    """Behavioral check of one executor (D-077). No baseline yet -> start one (no change).
    Otherwise one probe is tested against the baseline: improbable (p <= PROBE_ALPHA) ->
    a new baseline starts from this probe (the changed id revokes dependent cells); else the
    probe joins the baseline (self-tightening)."""
    bid = store.current_baseline(eid)
    if bid is None:
        return new_baseline(store, eid, ex)
    fp, ans, _ = probe(ex)
    store.record(eid, fp, "probe")
    p, flips, n = behavior_pvalue(store.baseline_runs(eid, bid), ans)
    if p <= PROBE_ALPHA:
        nbid = "probe:" + sha(f"{eid}|{bid}|{fp}|changed", 16)
        store.record_run(eid, nbid, ans)
        return nbid
    store.record_run(eid, bid, ans)
    return bid


def _kind(component: str) -> str:
    if component.startswith("verifier:"):
        return "verifier"
    if component in ("estimator", "policy", "template"):
        return "router" if component != "template" else "config"
    return "model"


def verifier_users(verifiers) -> dict[str, set[str]]:
    """Executor id -> the verifier deps ("verifier:<id>") whose checks call that executor
    (agreement verifiers and the composites that contain them)."""
    kinds = {v.id: v for v in verifiers}
    users: dict[str, set[str]] = {}
    for v in verifiers:
        members = [kinds[m] for m in v.members] if v.kind == "all" else [v]
        for m in members:
            if m.kind == "agreement" and m.executor:
                users.setdefault(m.executor, set()).add(f"verifier:{v.id}")
    return users


def check_changes(registry: SqliteCellRegistry, current: dict[str, str],
                  verifiers=None) -> ChangeReport:
    """`verifiers` (the configured list) lets an executor change also revoke the cells whose
    VERIFIER calls that executor (D-113; found on the real swap of D-112: t1b's cells are
    checked by agree-t1a, so a t1a swap changes their verifier)."""
    rep = ChangeReport(checked=dict(current))
    users = verifier_users(verifiers) if verifiers else {}
    # Behavioral baselines adopted after calibration: cells that depend on the executor but
    # never recorded a baseline take the current one (adoption is not a change).
    for comp, fp in current.items():
        if comp.endswith("@probe"):
            registry.adopt_dep(comp.removesuffix("@probe"), comp, fp)
    if "tiebreak" in current:  # placeholder from calibration (cells.py): adopt, not a change
        registry.adopt_placeholder("tiebreak", "local", current["tiebreak"])
    recorded: dict[str, set[str]] = {}
    for cell in registry.list_cells():
        if cell.state == "REVOKED":
            continue
        for comp, fp in cell.deps.items():
            recorded.setdefault(comp, set()).add(fp)
    for comp, olds in recorded.items():
        new = current.get(comp)
        if new is None:
            continue
        # like with like: a probe dep is only compared with a probe fingerprint
        comparable = {o for o in olds if o.split(":")[0] == new.split(":")[0]
                      or ":" not in o or ":" not in new}
        if not comparable or comparable == {new}:
            continue
        old = next(iter(comparable - {new}), None)
        if old is None:
            continue
        cells = registry.revoke(comp, new, f"{_kind(comp)} change: {comp}", kind=_kind(comp))
        for vdep in sorted(users.get(comp, ())):  # verifiers that call the changed executor
            cells += registry.revoke(vdep, f"{new}|{comp}",
                                     f"verifier change: {vdep} calls changed {comp}",
                                     kind="verifier")
        rep.changed[comp] = (old, new)
        rep.revoked[comp] = cells
    return rep
