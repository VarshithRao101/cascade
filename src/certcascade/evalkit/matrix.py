"""Label matrix access: per item, which executors were correct (and at what cost)."""

from __future__ import annotations

from dataclasses import dataclass

from certcascade.config.schema import CascadeConfig
from certcascade.evalkit.datasets import Item, load_split
from certcascade.evalkit.prompts import TEMPLATE_HASH
from certcascade.storage.db import Database

TASK_OF_DATASET = {"gsm8k": "math", "math500": "math", "mmlu_pro": "factual",
                   "humanevalplus": "code", "mbppplus": "code",
                   # hard suite (D-120); used only by worlds that list them in settings
                   "omnimath": "math", "olympiadbench": "math", "supergpqa": "factual",
                   "codecontests": "code"}
_ACTIVE = ["gsm8k", "humanevalplus", "math500", "mbppplus", "mmlu_pro"]


def set_active_datasets(names: list[str]) -> None:
    """The world's datasets (settings.datasets); set once by build_runtime."""
    unknown = set(names) - set(TASK_OF_DATASET)
    if unknown:
        raise ValueError(f"unknown datasets in settings: {sorted(unknown)}")
    _ACTIVE[:] = sorted(names)


def active_datasets() -> list[str]:
    return list(_ACTIVE)


def executor_order(cfg: CascadeConfig) -> list[str]:
    """All submodels ordered cheap -> strong by output price (tie: tier order)."""
    subs = cfg.models.all_submodels()
    tier_rank = {t: i for i, t in enumerate(("T0", "T1", "T2", "T3"))}
    return [sm.id for t, sm in sorted(
        subs, key=lambda ts: (cfg.prices.models[ts[1].id].output_per_mtok, tier_rank[ts[0]]))]


@dataclass
class LabeledItem:
    item: Item
    split: str
    task_type: str
    correct: dict[str, int]
    cost: dict[str, float]
    latency: dict[str, float]


def load_matrix(db: Database, splits: list[str], executors: list[str],
                datasets: list[str] | None = None,
                data_dir: str = "data", fill: frozenset[str] = frozenset()
                ) -> list[LabeledItem]:
    """`fill`: executors allowed to be missing (filled as unavailable: wrong, $0). Only for
    the frozen test, where an executor may have no labels at all (D-114); callers must not
    score a route through a filled executor."""
    q = ("SELECT item_id, executor_id, correct, cost_usd, latency_ms FROM labels "
         "WHERE prompt_hash=? AND sample=0")
    lab: dict[str, dict[str, tuple[int, float, float]]] = {}
    for r in db.query(q, (TEMPLATE_HASH,)):
        lab.setdefault(r[0], {})[r[1]] = (int(r[2]), float(r[3]), float(r[4]))
    names = datasets or active_datasets()
    out: list[LabeledItem] = []
    for split in splits:
        for name in names:
            for it in load_split(name, split, data_dir):
                row = lab.get(it.id)
                if row and fill:
                    row = {**{e: (0, 0.0, 0.0) for e in fill}, **row}
                if not row or not all(e in row for e in executors):
                    continue
                out.append(LabeledItem(
                    it, split, TASK_OF_DATASET[it.dataset],
                    {e: row[e][0] for e in executors}, {e: row[e][1] for e in executors},
                    {e: row[e][2] for e in executors}))
    return out


def load_length_matrix(db: Database) -> dict[str, dict[str, dict[str, tuple[int, int]]]]:
    """item_id -> executor_id -> length class -> (correct, tokens_out)."""
    out: dict[str, dict[str, dict[str, tuple[int, int]]]] = {}
    for r in db.query("SELECT item_id, executor_id, length_class, correct, tokens_out "
                      "FROM length_labels"):
        out.setdefault(r[0], {}).setdefault(r[1], {})[r[2]] = (int(r[3]), int(r[4]))
    return out


def load_verifier_matrix(db: Database) -> dict[tuple[str, str], dict[str, tuple[int, float]]]:
    """(item_id, executor_id) -> verifier_id -> (passed, cost). Not-applicable checks are
    stored as passed=0 (gated as a fail)."""
    out: dict[tuple[str, str], dict[str, tuple[int, float]]] = {}
    for r in db.query("SELECT item_id, executor_id, verifier_id, passed, applicable, cost_usd "
                      "FROM verifier_labels WHERE prompt_hash=?", (TEMPLATE_HASH,)):
        out.setdefault((r[0], r[1]), {})[r[2]] = (int(r[3]) * int(r[4]), float(r[5]))
    # D-089: local tie-break votes ride along under the pseudo-executor TB_KEY:
    # {choice ('' = no majority): (1, cost)}; see calibration.n1.attach_verdicts.
    try:
        for item, choice, cost in db.query("SELECT item_id, choice, cost_usd FROM tiebreak_labels"):
            out[(item, TB_KEY)] = {choice or "": (1, float(cost or 0.0))}
    except Exception:  # noqa: BLE001 - older world without the table: no tie-break data
        pass
    return out


TB_KEY = "__tiebreak__"
