import pytest
from pydantic import ValidationError

from certcascade.core.flags import Flags
from certcascade.core.ids import new_id, run_id, sha
from certcascade.core.types import CellKey, Estimate, Message, TaskRequest


def test_cell_id_format():
    k = CellKey(task_type="math", executor_id="t2a", verifier_id="sympy", band="4.0-5.5")
    assert k.cell_id == "math|t2a|sympy|4.0-5.5"
    k2 = k.model_copy(update={"length_class": "L1"})
    assert k2.cell_id.endswith("|L1")


def test_estimate_bounds():
    with pytest.raises(ValidationError):
        Estimate(score=10.5, uncertainty=0, task_type="math", verifiable=True,
                 length_class="L0", severity=0, estimator_version="x")


def test_task_request_last_user_text():
    t = TaskRequest(query_id="q", messages=[
        Message(role="user", content="first"),
        Message(role="assistant", content="a"),
        Message(role="user", content="second"),
    ])
    assert t.last_user_text == "second"


def test_task_request_needs_messages():
    with pytest.raises(ValidationError):
        TaskRequest(query_id="q", messages=[])


def test_ids():
    assert new_id("q").startswith("q_") and new_id("q") != new_id("q")
    assert run_id().startswith("run_")
    assert sha("abc") == sha("abc") and len(sha("abc")) == 16


def test_flags_default_on():
    f = Flags({"n5.carry_over": False})
    assert f.on("n5.enabled") and not f.on("n5.carry_over")
