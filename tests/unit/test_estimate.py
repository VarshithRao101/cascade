import shutil

import pytest
import yaml

from certcascade.config import load_config
from certcascade.config.loader import templates_dir
from certcascade.evalkit.estimate import (
    ApprovalRequired,
    PlanItem,
    check_approval,
    estimate,
)


def test_mock_plan_needs_no_approval():
    cfg = load_config(templates_dir())
    est = estimate(cfg, [PlanItem("mock-strong", "math", 100, 400.0)])
    assert not est.paid and est.total_calls == 100 and est.total_usd > 0
    check_approval(est, None)  # no exception
    assert "TOTAL" in est.table()


def test_paid_plan_requires_exact_code(tmp_path):
    d = tmp_path / "c"
    shutil.copytree(templates_dir(), d)
    m = yaml.safe_load((d / "models.yaml").read_text())
    m["providers"]["agg"] = {"kind": "openai_compatible", "base_url": "http://x/v1"}
    m["tiers"]["T3"]["submodels"][0].update(provider="agg")
    m["tiers"]["T3"]["submodels"][0].pop("mock")
    (d / "models.yaml").write_text(yaml.safe_dump(m))
    cfg = load_config(d)
    est = estimate(cfg, [PlanItem("mock-strong", "math", 10, 400.0)])
    assert est.paid
    with pytest.raises(ApprovalRequired, match=est.approval_code):
        check_approval(est, None)
    with pytest.raises(ApprovalRequired):
        check_approval(est, "wrong")
    check_approval(est, est.approval_code)
    # Any plan change changes the code.
    est2 = estimate(cfg, [PlanItem("mock-strong", "math", 11, 400.0)])
    assert est2.approval_code != est.approval_code


def test_cost_scales_linearly():
    cfg = load_config(templates_dir())
    a = estimate(cfg, [PlanItem("mock-mid", "code", 100, 800.0)]).total_usd
    b = estimate(cfg, [PlanItem("mock-mid", "code", 200, 800.0)]).total_usd
    assert b == pytest.approx(2 * a, rel=0.02)
