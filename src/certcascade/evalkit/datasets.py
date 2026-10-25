"""Dataset pull, normalization and frozen splits (docs/11 §1–2).

Layout:
  data/raw/<name>.jsonl     normalized items (gitignored; re-pullable)
  data/splits/<name>.json   {split: [item ids]} (committed)
  data/SPLITS.lock          per-dataset hashes of every split + seed + license (committed)
Once SPLITS.lock exists, re-splitting is refused unless forced. The test split is frozen
before any tuning (docs/11 §2).
"""

from __future__ import annotations

import ast
import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Grading = Literal["numeric", "math_expr", "mc", "code_tests", "code_io"]
SPLITS = {"train": 0.35, "audit": 0.10, "calibration": 0.25, "validation": 0.10, "test": 0.20}
SEED = 20261002
LETTERS = "ABCDEFGHIJ"

DATASETS = {
    # name: (hf repo, config, split, license as recorded on 2026-10-02)
    "gsm8k": ("openai/gsm8k", "main", "test", "MIT (HF card)"),
    "math500": ("HuggingFaceH4/MATH-500", None, "test",
                "card has no license field; source MATH (Hendrycks et al.) is MIT - verify"),
    "mmlu_pro": ("TIGER-Lab/MMLU-Pro", None, "test", "MIT (HF card)"),
    "humanevalplus": ("evalplus/humanevalplus", None, "test", "Apache-2.0 (HF card)"),
    "mbppplus": ("evalplus/mbppplus", None, "test", "Apache-2.0 (HF card)"),
    # HARD suite (D-120, 2026-10-25): olympiad math, graduate-level MC, contest code
    "omnimath": ("KbsdJames/Omni-MATH", None, "test", "Apache-2.0 (HF card)"),
    "olympiadbench": ("Hothan/OlympiadBench", "OE_TO_maths_en_COMP", "train",
                      "Apache-2.0 (HF card)"),
    "supergpqa": ("m-a-p/SuperGPQA", None, "train", "ODC-By (HF card)"),
    "codecontests": ("deepmind/code_contests", None, "test+valid+train[2 shards]",
                     "CC-BY-4.0 (HF card)"),
}
HARD = ("omnimath", "olympiadbench", "supergpqa", "codecontests")
MMLU_PRO_SAMPLE = 1400  # stratified by category, seeded
OMNI_MIN_DIFFICULTY, OMNI_SAMPLE = 6.0, 900
SGPQA_SAMPLE = 1300  # difficulty == "hard", stratified by discipline
CC_TRAIN_SHARDS = 2  # of 39; plus the full test and valid splits
CC_MAX_CASES, CC_MAX_INPUT = 12, 50_000  # hidden cases kept per problem, chars per input


class Item(BaseModel):
    id: str
    dataset: str
    task_type: str
    grading: Grading
    question: str
    answer: str
    choices: list[str] | None = None
    tests: str | None = None
    entry_point: str | None = None
    meta: dict = {}


# ---------------------------------------------------------------- normalizers
def _gsm8k(rows) -> list[Item]:
    out = []
    for i, r in enumerate(rows):
        gold = r["answer"].split("####")[-1].strip().replace(",", "")
        out.append(Item(id=f"gsm8k-{i:04d}", dataset="gsm8k", task_type="math",
                        grading="numeric", question=r["question"], answer=gold))
    return out


def _math500(rows) -> list[Item]:
    return [Item(id=f"math500-{i:03d}", dataset="math500", task_type="math", grading="math_expr",
                 question=r["problem"], answer=r["answer"],
                 meta={"subject": r["subject"], "level": int(r["level"]),
                       "unique_id": r["unique_id"]})
            for i, r in enumerate(rows)]


def _mmlu_pro(rows) -> list[Item]:
    by_cat: dict[str, list] = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)
    rng = random.Random(SEED)
    per_cat = max(1, MMLU_PRO_SAMPLE // len(by_cat))
    out = []
    for cat in sorted(by_cat):
        pick = sorted(rng.sample(by_cat[cat], min(per_cat, len(by_cat[cat]))),
                      key=lambda r: int(r["question_id"]))
        for r in pick:
            opts = r["options"]
            if not isinstance(opts, list):
                opts = ast.literal_eval(opts)
            lines = [f"{LETTERS[j]}. {o}" for j, o in enumerate(opts)]
            body = r["question"] + "\n" + "\n".join(lines)
            out.append(Item(id=f"mmlupro-{int(r['question_id']):05d}", dataset="mmlu_pro",
                            task_type="factual", grading="mc", question=body, answer=r["answer"],
                            choices=list(LETTERS[: len(opts)]),
                            meta={"category": cat, "src": r["src"]}))
    return out


def _humanevalplus(rows) -> list[Item]:
    return [Item(id=f"heplus-{r['task_id'].split('/')[-1]:0>3}", dataset="humanevalplus",
                 task_type="code", grading="code_tests", question=r["prompt"],
                 answer=r["prompt"] + r["canonical_solution"],
                 tests=r["test"] + f"\n\ncheck({r['entry_point']})\n",
                 entry_point=r["entry_point"])
            for r in rows]


def _mbppplus(rows) -> list[Item]:
    out = []
    for r in rows:
        tl = r["test_list"]
        if not isinstance(tl, list):
            tl = ast.literal_eval(tl)
        example = tl[0] if tl else ""
        fn = re.search(r"def\s+(\w+)\s*\(", r["code"])
        q = f"{r['prompt']}\nYour code should pass this test:\n{example}"
        out.append(Item(id=f"mbppplus-{int(r['task_id']):03d}", dataset="mbppplus",
                        task_type="code", grading="code_tests", question=q, answer=r["code"],
                        tests=r["test"], entry_point=fn.group(1) if fn else None))
    return out


def _parses(ans: str) -> bool:
    """Gold answers Math-Verify can read (drops proofs and free-text answers)."""
    from math_verify import parse

    try:
        return bool(parse("$" + ans + "$", parsing_timeout=None))  # no subprocess timer on Windows
    except Exception:  # noqa: BLE001 - unparsable gold: not gradable automatically
        return False


def _omnimath(rows) -> list[Item]:
    keep = [(i, r) for i, r in enumerate(rows)
            if float(r["difficulty"]) >= OMNI_MIN_DIFFICULTY and len(r["answer"]) <= 80
            and _parses(r["answer"])]
    rng = random.Random(SEED)
    keep = sorted(rng.sample(keep, min(OMNI_SAMPLE, len(keep))), key=lambda t: t[0])
    return [Item(id=f"omni-{i:04d}", dataset="omnimath", task_type="math", grading="math_expr",
                 question=r["problem"], answer=r["answer"],
                 meta={"level": int(float(r["difficulty"])), "source": r["source"]})
            for i, r in keep]


def _olympiadbench(rows) -> list[Item]:
    out = []
    for r in rows:
        fa = r["final_answer"]
        fa = fa if isinstance(fa, list) else ast.literal_eval(fa)
        if (str(r["is_multiple_answer"]) == "True" or r.get("unit") not in (None, "None", "")
                or len(fa) != 1 or not _parses(fa[0].strip("$"))):
            continue
        q = r["question"] if r.get("context") in (None, "None", "") else \
            r["context"] + "\n\n" + r["question"]
        out.append(Item(id=f"olymp-{int(r['id']):05d}", dataset="olympiadbench", task_type="math",
                        grading="math_expr", question=q, answer=fa[0].strip("$"),
                        meta={"category": r["subfield"]}))
    return out


def _supergpqa(rows) -> list[Item]:
    hard = [r for r in rows if r["difficulty"] == "hard" and len(r["options"]) <= len(LETTERS)]
    by_disc: dict[str, list] = defaultdict(list)
    for r in hard:
        by_disc[r["discipline"]].append(r)
    rng = random.Random(SEED)
    total = len(hard)
    out = []
    for disc in sorted(by_disc):
        rs = sorted(by_disc[disc], key=lambda r: r["uuid"])
        k = max(1, round(SGPQA_SAMPLE * len(rs) / total))
        for r in sorted(rng.sample(rs, min(k, len(rs))), key=lambda r: r["uuid"]):
            opts = r["options"]
            body = r["question"] + "\n" + "\n".join(f"{LETTERS[j]}. {o}"
                                                    for j, o in enumerate(opts))
            out.append(Item(id=f"sgpqa-{r['uuid'][:12]}", dataset="supergpqa", task_type="factual",
                            grading="mc", question=body, answer=r["answer_letter"],
                            choices=list(LETTERS[: len(opts)]),
                            meta={"category": disc, "field": r["field"]}))
    return out


def _codecontests(rows) -> list[Item]:
    from certcascade.evalkit.io_harness import format_examples

    def cases(t) -> list[tuple[str, str]]:
        return [(i, o) for i, o in zip(t["input"], t["output"], strict=False)
                if len(i) <= CC_MAX_INPUT and len(o) <= CC_MAX_INPUT]

    out, seen = [], set()
    for r in rows:
        sols = r["solutions"]
        py = [s for lang, s in zip(sols["language"], sols["solution"], strict=False) if lang == 3]
        pub = cases(r["public_tests"])
        hidden = pub + cases(r["private_tests"]) + cases(r["generated_tests"])
        slug = re.sub(r"[^A-Za-z0-9]+", "_", r["name"]).strip("_")[:40]
        if (not py or not pub or r["input_file"] or r["output_file"] or slug in seen
                or len(hidden) < 3):
            continue
        seen.add(slug)
        rating = int(r["cf_rating"] or 0)
        limit = int(r["time_limit"]["seconds"] or 2) if r["time_limit"] else 2
        q = (r["description"].strip() + f"\n\nTime limit: {limit} s per test.\n"
             "Visible examples:\n" + format_examples(pub[:3]))
        out.append(Item(id=f"cc-{slug}", dataset="codecontests", task_type="code",
                        grading="code_io", question=q, answer=py[0],
                        tests=json.dumps(hidden[:CC_MAX_CASES]),
                        meta={"level": min(35, rating // 100) if rating else 0,
                              "time_limit": limit}))
    return out


NORMALIZERS = {"gsm8k": _gsm8k, "math500": _math500, "mmlu_pro": _mmlu_pro,
               "humanevalplus": _humanevalplus, "mbppplus": _mbppplus,
               "omnimath": _omnimath, "olympiadbench": _olympiadbench,
               "supergpqa": _supergpqa, "codecontests": _codecontests}


def _rows(name: str):
    from datasets import load_dataset

    repo, cfg, split, _ = DATASETS[name]
    if name != "codecontests":
        return load_dataset(repo, cfg, split=split)
    # Only the needed shards, read directly (the builder's disk check wants the full 25 GB).
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download, list_repo_files

    files = sorted(f for f in list_repo_files(repo, repo_type="dataset") if f.endswith(".parquet"))
    pick = ([f for f in files if "/test-" in f] + [f for f in files if "/valid-" in f]
            + [f for f in files if "/train-" in f][:CC_TRAIN_SHARDS])
    rows: list[dict] = []
    for f in pick:
        rows += pq.read_table(hf_hub_download(repo, f, repo_type="dataset")).to_pylist()
    return rows


# ---------------------------------------------------------------- pull / load
def pull(name: str, data_dir: str | Path = "data") -> Path:
    rows = _rows(name)
    items = NORMALIZERS[name](rows)
    out = Path(data_dir) / "raw" / f"{name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(it.model_dump_json() + "\n")
    return out


def load_items(name: str, data_dir: str | Path = "data") -> list[Item]:
    p = Path(data_dir) / "raw" / f"{name}.jsonl"
    return [Item.model_validate_json(line) for line in p.read_text("utf-8").splitlines() if line]


# ---------------------------------------------------------------- splits
def _strata(it: Item) -> str:
    return str(it.meta.get("category") or it.meta.get("level") or it.task_type)


def assign_splits(items: list[Item], seed: int = SEED) -> dict[str, list[str]]:
    """Stratified (by category/level) seeded assignment to the five splits."""
    groups: dict[str, list[str]] = defaultdict(list)
    for it in items:
        groups[_strata(it)].append(it.id)
    rng = random.Random(seed)
    out: dict[str, list[str]] = {s: [] for s in SPLITS}
    names = list(SPLITS)
    for key in sorted(groups):
        ids = sorted(groups[key])
        rng.shuffle(ids)
        n = len(ids)
        bounds, acc = [], 0.0
        for s in names:
            acc += SPLITS[s]
            bounds.append(round(acc * n))
        start = 0
        for s, end in zip(names, bounds, strict=True):
            out[s].extend(ids[start:end])
            start = end
    return {s: sorted(v) for s, v in out.items()}


def _h(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:16]


def freeze_splits(name: str, data_dir: str | Path = "data", force: bool = False) -> dict:
    d = Path(data_dir)
    lock_path = d / "SPLITS.lock"
    lock = json.loads(lock_path.read_text()) if lock_path.exists() else {}
    items = load_items(name, d)
    splits = assign_splits(items)
    entry = {"n": len(items), "seed": SEED, "license": DATASETS[name][3],
             "source": DATASETS[name][0], "hashes": {s: _h(v) for s, v in splits.items()},
             "sizes": {s: len(v) for s, v in splits.items()}}
    if name in lock and lock[name]["hashes"] != entry["hashes"] and not force:
        raise RuntimeError(f"{name}: splits differ from SPLITS.lock; refusing (frozen). "
                           "Use force only with owner approval.")
    (d / "splits").mkdir(parents=True, exist_ok=True)
    (d / "splits" / f"{name}.json").write_text(json.dumps(splits, indent=1), encoding="utf-8")
    lock[name] = entry
    lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True), encoding="utf-8")
    return entry


def exclusions(data_dir: str | Path = "data") -> dict[str, str]:
    p = Path(data_dir) / "EXCLUSIONS.json"
    if not p.exists():
        return {}
    return {k: v for k, v in json.loads(p.read_text("utf-8")).items() if not k.startswith("_")}


def load_split(name: str, split: str, data_dir: str | Path = "data",
               apply_exclusions: bool = True) -> list[Item]:
    """Items of one frozen split. Gold-broken items (data/EXCLUSIONS.json) are dropped."""
    d = Path(data_dir)
    ids = set(json.loads((d / "splits" / f"{name}.json").read_text())[split])
    lock = json.loads((d / "SPLITS.lock").read_text())
    if _h(sorted(ids)) != lock[name]["hashes"][split]:
        raise RuntimeError(f"{name}/{split}: split file does not match SPLITS.lock")
    skip = exclusions(d) if apply_exclusions else {}
    return [it for it in load_items(name, d) if it.id in ids and it.id not in skip]
