import shutil

import pytest
import yaml

from certcascade.config.loader import templates_dir
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.estimate import ApprovalRequired
from certcascade.evalkit.labels import collect_labels, plan_for
from certcascade.runtime import build_runtime


def _items() -> list[tuple[str, Item]]:
    out = []
    for i in range(30):
        out.append(("train", Item(id=f"n{i}", dataset="toy", task_type="math", grading="numeric",
                                  question=f"{i}+1?", answer=str(i + 1))))
    for i in range(10):
        out.append(("calibration", Item(id=f"m{i}", dataset="toymc", task_type="factual",
                                        grading="mc", question="pick", answer="C",
                                        choices=list("ABCD"))))
    out.append(("calibration", Item(
        id="c0", dataset="toycode", task_type="code", grading="code_tests", question="add",
        answer="def add(a, b):\n    return a + b", tests="assert add(1, 2) == 3\n",
        entry_point="add")))
    return out


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "l.db"),
                      runs_dir=str(tmp_path / "runs"))
    yield r
    r.close()


EXECS = ["mock-small", "mock-mid", "mock-strong"]


def test_collect_labels_mock_and_resume(rt):
    s = collect_labels(rt, _items(), EXECS, workers=4)
    assert s.planned == 41 * 3 and s.done == 123 and s.errors == 0
    n = rt.db.query("SELECT COUNT(*) FROM labels")[0][0]
    assert n == 123
    # stronger mock tiers are more accurate on the same items
    acc = {ex: sum(v.values()) / len(v) for ex, v in s.accuracy.items()}
    assert acc["mock-strong"] >= acc["mock-small"]
    rows, cost = rt.ledger.reconcile(s.run_id)
    assert cost == pytest.approx(s.cost_usd)
    # resume: nothing new to do
    s2 = collect_labels(rt, _items(), EXECS)
    assert s2.done == 0 and s2.skipped_existing == 123


def test_test_split_refused(rt):
    with pytest.raises(ValueError, match="frozen test split"):
        collect_labels(rt, [("test", _items()[0][1])], EXECS)


def test_paid_plan_requires_approval(tmp_path):
    d = tmp_path / "c"
    shutil.copytree(templates_dir(), d)
    m = yaml.safe_load((d / "models.yaml").read_text())
    m["providers"]["agg"] = {"kind": "openai_compatible", "base_url": "http://127.0.0.1:9/v1"}
    m["tiers"]["T3"]["submodels"][0].update(provider="agg")
    m["tiers"]["T3"]["submodels"][0].pop("mock")
    (d / "models.yaml").write_text(yaml.safe_dump(m))
    rt = build_runtime(d, db_path=str(tmp_path / "p.db"), runs_dir=str(tmp_path / "r"))
    try:
        est = plan_for(rt, _items(), EXECS)
        assert est.paid
        with pytest.raises(ApprovalRequired):
            collect_labels(rt, _items(), EXECS)
        assert rt.db.query("SELECT COUNT(*) FROM labels")[0][0] == 0  # nothing ran
    finally:
        rt.close()


def test_verifier_labels_mock_world(rt):
    from certcascade.evalkit.verifier_labels import collect_verifier_labels

    items = _items()
    collect_labels(rt, items, EXECS)
    est, s = collect_verifier_labels(rt, ["train", "calibration"], items=items)
    assert not est.paid and s.done > 0 and s.errors == 0
    rows = rt.db.query("SELECT executor_id, verifier_id, applicable FROM verifier_labels")
    pairs = {(r[0], r[1]) for r in rows}
    assert ("mock-mid", "mock-agree") not in pairs  # never its own second opinion
    assert ("mock-small", "mock-agree") in pairs and ("mock-strong", "mock-check") in pairs
    code_agree = rt.db.query("SELECT applicable FROM verifier_labels WHERE item_id='c0' "
                             "AND verifier_id='mock-agree'")
    assert all(r[0] == 0 for r in code_agree)  # no answer comparison for code
    _, again = collect_verifier_labels(rt, ["train", "calibration"], items=items)
    assert again.done == 0 and again.skipped_existing == s.done
    with pytest.raises(ValueError):
        collect_verifier_labels(rt, ["test"], items=items)
