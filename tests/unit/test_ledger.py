import json

import pytest

from certcascade.config import load_config
from certcascade.config.loader import templates_dir
from certcascade.core.errors import LedgerMismatchError, UnknownPriceError
from certcascade.core.types import CostRow
from certcascade.ledger import Ledger, Pricer, run_summary
from certcascade.storage import Database


@pytest.fixture
def ledger(tmp_path):
    db = Database(tmp_path / "t.db")
    yield Ledger(db, tmp_path / "runs")
    db.close()


def _row(q: str, term: str = "generation", cost: float = 0.001, **kw) -> CostRow:
    return CostRow(run_id="r1", query_id=q, stage="S6", component="x", cost_term=term,
                   executor_id="mock-strong", tokens_in=10, tokens_out=20, cost_usd=cost,
                   latency_ms=100.0, **kw)


def test_pricer_math_and_refusal():
    p = Pricer(load_config(templates_dir()).prices)
    # mock-strong: 3.00 in, 15.00 out, 0.30 cached per 1M tokens
    assert p.cost("mock-strong", 1000, 100, cached=200) == pytest.approx(
        (800 * 3.0 + 200 * 0.3 + 100 * 15.0) / 1e6)
    with pytest.raises(UnknownPriceError):
        p.cost("not-a-model", 1, 1)


def test_write_and_reconcile(ledger):
    ledger.write([_row("q1"), _row("q1", "verifier", 0.0), _row("q2")])
    n, cost = ledger.reconcile("r1")
    assert n == 3 and cost == pytest.approx(0.002)


def test_reconcile_detects_tampering(ledger):
    ledger.write([_row("q1")])
    p = ledger.jsonl_path("r1")
    d = json.loads(p.read_text().splitlines()[0])
    d["cost_usd"] = 99.0
    p.write_text(json.dumps(d) + "\n")
    with pytest.raises(LedgerMismatchError):
        ledger.reconcile("r1")


def test_summary(ledger):
    ledger.write([_row("q1"), _row("q2"), _row("q2", "verifier", 0.0005)])
    s = run_summary(ledger.db, "r1")
    assert s["queries"] == 2
    assert s["usd_per_1k"] == pytest.approx(0.0025 / 2 * 1000)
    assert s["by_term_usd"]["verifier"] == pytest.approx(0.0005)
    assert s["router_overhead_pct"] == pytest.approx(20.0)
