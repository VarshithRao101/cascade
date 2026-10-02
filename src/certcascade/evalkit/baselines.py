"""Baselines A (strong-only), A0 (cheapest-only), B (RouteLLM) from the label matrix.

Single-model baselines are exact replays of the labels (same prompts, same answers).
B routes each item to strong or weak by RouteLLM's score against a threshold τ. τ is
chosen on a *different* split from the one reported (default: chosen on calibration,
reported on validation) so the B numbers are not tuned on the data they are reported on.
The frozen test split is used only for final reporting (docs/11 §2).
All accuracies carry seeded bootstrap 95% CIs (docs/11 §8).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from certcascade.config.schema import CascadeConfig
from certcascade.evalkit.prompts import TEMPLATE_HASH
from certcascade.storage.db import Database

BOOT = 1000
SEED = 20261002


@dataclass
class Row:
    item_id: str
    dataset: str
    correct: dict[str, int]
    cost: dict[str, float]
    latency: dict[str, float]
    tokens: dict[str, tuple[int, int]]


@dataclass
class SetupResult:
    name: str
    n: int
    acc: float
    ci: tuple[float, float]
    usd_per_1k: float
    tokens_in_per_q: float
    tokens_out_per_q: float
    p50_ms: float
    p95_ms: float
    strong_share: float
    by_dataset: dict[str, float] = field(default_factory=dict)
    note: str = ""


def load_rows(db: Database, split: str, executors: list[str]) -> list[Row]:
    q = ("SELECT item_id, dataset, executor_id, correct, cost_usd, latency_ms, tokens_in, "
         "tokens_out FROM labels WHERE split=? AND prompt_hash=? AND sample=0")
    by: dict[str, Row] = {}
    for r in db.query(q, (split, TEMPLATE_HASH)):
        if r["executor_id"] not in executors:
            continue
        row = by.setdefault(r["item_id"], Row(r["item_id"], r["dataset"], {}, {}, {}, {}))
        ex = r["executor_id"]
        row.correct[ex] = int(r["correct"])
        row.cost[ex] = float(r["cost_usd"])
        row.latency[ex] = float(r["latency_ms"])
        row.tokens[ex] = (int(r["tokens_in"]), int(r["tokens_out"]))
    return [row for row in by.values() if all(e in row.correct for e in executors)]


def _ci(values: list[int]) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    rng = random.Random(SEED)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOT))
    return means[int(0.025 * BOOT)], means[int(0.975 * BOOT) - 1]


def _pct(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))] if s else 0.0


def evaluate(rows: list[Row], choice: dict[str, str], name: str,
             router_ms: dict[str, float] | None = None, strong: str = "",
             note: str = "") -> SetupResult:
    """choice: item_id -> executor used."""
    corr = [rows_i.correct[choice[rows_i.item_id]] for rows_i in rows]
    cost = [r.cost[choice[r.item_id]] for r in rows]
    lat = [r.latency[choice[r.item_id]] + (router_ms or {}).get(r.item_id, 0.0) for r in rows]
    tin = [r.tokens[choice[r.item_id]][0] for r in rows]
    tout = [r.tokens[choice[r.item_id]][1] for r in rows]
    by_ds: dict[str, list[int]] = {}
    for r, c in zip(rows, corr, strict=True):
        by_ds.setdefault(r.dataset, []).append(c)
    n = len(rows)
    return SetupResult(
        name=name, n=n, acc=sum(corr) / n if n else 0.0, ci=_ci(corr),
        usd_per_1k=(sum(cost) / n * 1000) if n else 0.0,
        tokens_in_per_q=sum(tin) / n if n else 0.0, tokens_out_per_q=sum(tout) / n if n else 0.0,
        p50_ms=_pct(lat, 0.5), p95_ms=_pct(lat, 0.95),
        strong_share=(sum(choice[r.item_id] == strong for r in rows) / n) if n else 0.0,
        by_dataset={k: sum(v) / len(v) for k, v in sorted(by_ds.items())}, note=note)


def pick_threshold(rows: list[Row], scores: dict[str, float], strong: str, weak: str,
                   max_acc_drop: float = 0.01) -> float:
    """Cheapest τ whose accuracy is within `max_acc_drop` of strong-only on `rows`."""
    a_strong = sum(r.correct[strong] for r in rows) / len(rows)
    best = 0.0  # τ=0 sends everything to strong (always feasible)
    for t in sorted({0.0, *[scores[r.item_id] for r in rows]}):
        acc = sum(r.correct[strong if scores[r.item_id] >= t else weak] for r in rows) / len(rows)
        if acc >= a_strong - max_acc_drop:
            best = t
    return best


def run_baselines(db: Database, cfg: CascadeConfig, report_split: str = "validation",
                  tune_split: str = "calibration", use_routellm: bool = True,
                  out_dir: str | Path | None = None) -> dict:
    subs = cfg.models.all_submodels()
    strong = cfg.models.tiers[cfg.policy.strong_tier].submodels[0].id
    price = {sm.id: cfg.prices.models[sm.id].output_per_mtok for _, sm in subs}
    weak = min(price, key=price.get)
    execs = sorted({strong, weak})
    rows = load_rows(db, report_split, execs)
    results = [
        evaluate(rows, {r.item_id: strong for r in rows}, "A strong-only", strong=strong),
        evaluate(rows, {r.item_id: weak for r in rows}, "A0 cheapest-only", strong=strong),
    ]
    tau = None
    if use_routellm and rows:
        from certcascade.evalkit.datasets import load_items
        from certcascade.evalkit.routellm_b import score_items

        ds_names = sorted({r.dataset for r in rows})
        all_items = [it for n in ds_names for it in load_items(n)]
        sc = score_items(all_items)
        tune_rows = load_rows(db, tune_split, execs)
        scores = {k: v["score"] for k, v in sc.items()}
        tau = pick_threshold(tune_rows, scores, strong, weak) if tune_rows else 0.5
        choice = {r.item_id: (strong if scores[r.item_id] >= tau else weak) for r in rows}
        results.append(evaluate(
            rows, choice, "B RouteLLM-bert", router_ms={k: v["ms"] for k, v in sc.items()},
            strong=strong, note=f"tau={tau:.4f} chosen on '{tune_split}' (acc within 1 pt of A)"))
    out = {"report_split": report_split, "tune_split": tune_split, "strong": strong,
           "weak": weak, "tau": tau, "template_hash": TEMPLATE_HASH,
           "results": [r.__dict__ for r in results]}
    out["table"] = format_table(results, report_split)
    if out_dir:
        p = Path(out_dir)
        p.mkdir(parents=True, exist_ok=True)
        (p / "baselines.json").write_text(json.dumps(out, indent=2, default=list))
        (p / "baselines.md").write_text(out["table"] + "\n", encoding="utf-8")
    return out


def format_table(results: list[SetupResult], split: str) -> str:
    lines = [f"Baselines on split '{split}' (n per setup shown; 95% bootstrap CI)",
             "| Setup | n | Accuracy [95% CI] | $/1k q | tok in/q | tok out/q | p50 ms | p95 ms "
             "| strong share | per dataset |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        ds = ", ".join(f"{k} {v:.1%}" for k, v in r.by_dataset.items())
        lines.append(
            f"| {r.name} | {r.n} | {r.acc:.1%} [{r.ci[0]:.1%}, {r.ci[1]:.1%}] | "
            f"{r.usd_per_1k:.4f} | {r.tokens_in_per_q:.0f} | {r.tokens_out_per_q:.0f} | "
            f"{r.p50_ms:.0f} | {r.p95_ms:.0f} | {r.strong_share:.0%} | {ds} |")
        if r.note:
            lines.append(f"|  -> {r.note} |||||||||||")
    return "\n".join(lines)
