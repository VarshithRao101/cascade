"""N5 change detection, part 2: the change bus (docs/03 N5 mechanisms 2-4, docs/08 §7).

Components and their fingerprints (cell deps use the same keys):
  <executor id>        "probe:…" (canary behavior) or, if never probed, "meta:…"
  <executor id>@meta   "meta:…" provider metadata (free check for announced changes)
  verifier:<id>        hash of the verifier's configuration
  estimator, policy    versions of the calibrated artifacts
  template             prompt-template hash
A check compares the current fingerprint of every component with the value each live cell
recorded; a mismatch revokes exactly the dependent cells (localization) and records a change
event. Executor deps are compared like with like: a "probe:" dep is only checked by a probe.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from certcascade.certificate.fingerprint import FingerprintStore, metadata_fp, probe
from certcascade.certificate.registry import SqliteCellRegistry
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
        if store is not None:
            store.record(eid, meta, "meta")
        if use_probes:
            fp, _, _ = probe(ex)
            if store is not None:
                store.record(eid, fp, "probe")
        else:
            fp = meta
        fps[eid] = fp  # behavior (probe) when probed, else metadata
    for v in pipeline.cfg.verifiers.verifiers:
        fps[f"verifier:{v.id}"] = sha(v.model_dump_json(), 16)
    d = pipeline._d_components()
    if d is not None:
        fps["estimator"] = d[0].version
        fps["policy"] = d[1].version
    fps["template"] = TEMPLATE_HASH
    return fps


def _kind(component: str) -> str:
    if component.startswith("verifier:"):
        return "verifier"
    if component in ("estimator", "policy", "template"):
        return "router" if component != "template" else "config"
    return "model"


def check_changes(registry: SqliteCellRegistry, current: dict[str, str]) -> ChangeReport:
    rep = ChangeReport(checked=dict(current))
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
        rep.changed[comp] = (old, new)
        rep.revoked[comp] = cells
    return rep
