import json
from pathlib import Path

import pytest

from certcascade.evalkit import datasets as ds
from certcascade.evalkit.datasets import Item, assign_splits, freeze_splits, load_split


def _items(n: int, cats: int = 4) -> list[Item]:
    return [Item(id=f"x-{i:04d}", dataset="toy", task_type="math", grading="numeric",
                 question=f"q{i}", answer=str(i), meta={"category": f"c{i % cats}"})
            for i in range(n)]


def test_splits_disjoint_complete_and_proportional():
    items = _items(1000)
    s = assign_splits(items)
    all_ids = [i for v in s.values() for i in v]
    assert len(all_ids) == len(set(all_ids)) == 1000
    for name, share in ds.SPLITS.items():
        assert abs(len(s[name]) / 1000 - share) < 0.01


def test_splits_deterministic():
    assert assign_splits(_items(300)) == assign_splits(_items(300))


@pytest.fixture
def toy_dir(tmp_path, monkeypatch):
    monkeypatch.setitem(ds.DATASETS, "toy", ("local/toy", None, "test", "TEST"))
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "toy.jsonl").write_text("\n".join(i.model_dump_json() for i in _items(200)))
    return tmp_path


def test_freeze_and_load(toy_dir):
    e = freeze_splits("toy", toy_dir)
    assert e["n"] == 200 and sum(e["sizes"].values()) == 200
    test = load_split("toy", "test", toy_dir)
    assert len(test) == e["sizes"]["test"]


def test_frozen_lock_refuses_changed_splits(toy_dir):
    freeze_splits("toy", toy_dir)
    lock = json.loads((toy_dir / "SPLITS.lock").read_text())
    lock["toy"]["hashes"]["test"] = "tampered"
    (toy_dir / "SPLITS.lock").write_text(json.dumps(lock))
    with pytest.raises(RuntimeError, match="refusing"):
        freeze_splits("toy", toy_dir)


def test_tampered_split_file_detected(toy_dir):
    freeze_splits("toy", toy_dir)
    p = toy_dir / "splits" / "toy.json"
    s = json.loads(p.read_text())
    s["test"].append(s["train"].pop())
    p.write_text(json.dumps(s))
    with pytest.raises(RuntimeError, match="does not match"):
        load_split("toy", "test", toy_dir)


REAL = Path("data/SPLITS.lock")


@pytest.mark.skipif(not REAL.exists(), reason="datasets not pulled")
def test_real_lock_covers_all_datasets():
    lock = json.loads(REAL.read_text())
    assert set(lock) >= set(ds.DATASETS) - {"toy"}
    assert lock["gsm8k"]["n"] == 1319 and lock["math500"]["n"] == 500
