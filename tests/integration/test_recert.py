"""P6 part 6.3: replay + carry-over (Lemma B) on a toy world."""

import pytest

from certcascade.certificate.recert import equivalent, replay_executor
from certcascade.config.loader import templates_dir
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.grading import grade
from certcascade.evalkit.labels import collect_labels
from certcascade.executors.mock import MockExecutor
from certcascade.runtime import build_runtime

NUM = Item(id="n0", dataset="toy", task_type="math", grading="numeric", question="1+1?",
           answer="2")
MC = Item(id="m0", dataset="toymc", task_type="factual", grading="mc", question="pick",
          answer="C", choices=list("ABCD"))
CODE = Item(id="c0", dataset="toycode", task_type="code", grading="code_tests",
            question="add", answer="def add(a, b):\n    return a + b",
            tests="assert add(1, 2) == 3\n", entry_point="add")


@pytest.mark.parametrize("item,old,new,eq", [
    (NUM, "The answer is 2.", "So we get 2.0", True),
    (NUM, "Answer: 2", "Answer: 3", False),
    (NUM, "no number", "still none", False),
    (MC, "Answer: C", "The answer is C", True),
    (MC, "Answer: C", "Answer: D", False),
    (CODE, "```python\ndef add(a, b):\n    return a + b\n```",
     "```python\ndef add(a, b):   \n    return a + b\n```", True),
    (CODE, "```python\ndef add(a, b):\n    return a + b\n```",
     "```python\ndef add(a, b):\n    return b + a\n```", False),
])
def test_equivalence_is_sound(item, old, new, eq):
    assert equivalent(item, old, new) is eq
    if eq:  # Lemma B: Eq => identical correctness label
        assert grade(item, old)[0] == grade(item, new)[0]


def _items():
    out = [("calibration", Item(id=f"n{i}", dataset="toy", task_type="math",
                                grading="numeric", question=f"{i}+1?", answer=str(i + 1)))
           for i in range(60)]
    return out


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "r.db"),
                      runs_dir=str(tmp_path / "runs"))
    yield r
    r.close()


def test_replay_carries_unchanged_and_relabels_flips(rt):
    items = _items()
    collect_labels(rt, items, ["mock-mid"])
    old = {r[0]: r[1] for r in rt.db.query("SELECT item_id, correct FROM labels")}
    ex = rt.pipeline.executors["mock-mid"]
    # small model update: same name (same random draws), slightly lower skill
    rt.pipeline.executors["mock-mid"] = MockExecutor(ex.id, ex.model,
                                                     ex.params.model_copy(update={"skill": 0.80}))
    rid = rt.pipeline.start_run(setup="RECERT")
    rep = replay_executor(rt, "mock-mid", items, rid)
    assert rep.replayed == 60 and rep.carried + rep.flips == 60
    assert 0 < rep.flips < 60 and rep.label_savings > 0.5
    new = {r[0]: r[1] for r in rt.db.query("SELECT item_id, correct FROM labels")}
    assert sum(old[k] != new[k] for k in old) == rep.labels_changed
    assert rt.db.query("SELECT COUNT(*) FROM replays")[0][0] == 60
    assert rt.db.query("SELECT COUNT(*) FROM ledger_events WHERE stage='RECERT' "
                       "AND cost_term='recert'")[0][0] == 60


def test_carry_over_off_relabels_everything(rt):
    items = _items()
    collect_labels(rt, items, ["mock-mid"])
    rid = rt.pipeline.start_run(setup="RECERT")
    rep = replay_executor(rt, "mock-mid", items, rid, carry_over=False)
    assert rep.flips == 60 and rep.carried == 0 and rep.labels_changed == 0


def test_unchanged_model_needs_no_labels(rt):
    items = _items()
    collect_labels(rt, items, ["mock-small"])
    rep = replay_executor(rt, "mock-small", items, rt.pipeline.start_run(setup="RECERT"))
    assert rep.flips == 0 and rep.label_savings == 1.0
