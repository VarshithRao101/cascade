"""D-106: answer certificates (#2), retroactive recall window (#1), dependency DAG (#3)."""

import shutil
import time
from pathlib import Path

import pytest

from certcascade.certificate import answer_cert
from certcascade.core.types import Message, Overrides, TaskRequest
from certcascade.runtime import build_runtime
from certcascade.storage.db import Database

SIGNED = dict(eps=0.05, delta=0.1, assurance="certified", deps={"t1a": "meta:x"})


def _issue(db, signer, cell="math|t1a|none|0-3", epoch=1, parents=None, text="q"):
    return answer_cert.issue(db, signer, query_id="q", query_text=text, answer="42",
                             cell_id=cell, epoch=epoch, parents=parents, **SIGNED)


def test_signature_verifies_and_detects_tampering(tmp_path):
    db = Database(tmp_path / "c.db")
    s = answer_cert.Signer(tmp_path / "k.pem")
    tok = _issue(db, s)
    assert answer_cert.verify(tok, s.public_pem())
    assert not answer_cert.verify({**tok, "answer_hash": "0" * 64}, s.public_pem())
    s2 = answer_cert.Signer(tmp_path / "k.pem")  # key persists across restarts
    assert s2.public_pem() == s.public_pem()


def test_window_revokes_only_answers_after_the_last_good_check(tmp_path):
    db = Database(tmp_path / "c.db")
    s = answer_cert.Signer(None)
    before = _issue(db, s)["cert_id"]
    time.sleep(0.01)
    db.execute("INSERT INTO fingerprints (component, ts, fp, method) VALUES (?,?,?,?)",
               ("t1a", answer_cert.now_iso(), "meta:x", "meta"))
    time.sleep(0.01)
    after = _issue(db, s)["cert_id"]
    since = answer_cert.window_start(db, "t1a", "meta:x")
    out = answer_cert.revoke_cells(db, [("math|t1a|none|0-3", 1)], since, "model change")
    assert out == [after]
    assert answer_cert.status(db, before)["status"] == "valid"
    assert answer_cert.status(db, after)["status"] == "revoked"
    assert [r["cert_id"] for r in answer_cert.crl(db)] == [after]


def test_revocation_propagates_through_the_dependency_dag_only(tmp_path):
    db = Database(tmp_path / "c.db")
    s = answer_cert.Signer(None)
    a = _issue(db, s)["cert_id"]
    b = _issue(db, s, cell="code|t3a|none|all", parents=[a])["cert_id"]
    c = _issue(db, s, cell="code|t3a|none|all", parents=[b])["cert_id"]
    d = _issue(db, s, cell="code|t3a|none|all")["cert_id"]  # independent branch
    out = answer_cert.revoke_certs(db, [a], "swap")
    assert set(out) == {a, b, c}
    assert answer_cert.status(db, d)["status"] == "valid"
    assert "depends on a revoked answer" in answer_cert.status(db, c)["reason"]


@pytest.mark.skipif(not Path("runs/mockcheck/cascade.db").exists(),
                    reason="mock world runs/mockcheck not present (fresh checkout)")
def test_pipeline_issues_certs_and_registry_revocation_recalls_them(tmp_path):
    db = tmp_path / "mock.db"
    shutil.copy("runs/mockcheck/cascade.db", db)
    rt = build_runtime("runs/mockcheck/config", db_path=str(db), runs_dir=str(tmp_path))

    def ask(text, parents=()):
        return rt.pipeline.handle(TaskRequest(
            query_id=f"x{time.time_ns()}", profile="cascade", source="openai_api",
            overrides=Overrides(depends_on=list(parents)),
            messages=[Message(role="user", content=text)]))

    r1 = ask("A shop has 12 apples and sells 5. How many are left? Explain briefly.")
    tok = r1.answer_certificate
    assert tok and answer_cert.verify(tok, rt.pipeline.signer.public_pem())
    r2 = ask("Using the previous result, double it and explain.", [tok["cert_id"]])
    child = r2.answer_certificate["cert_id"]
    # a model change on every component the first answer's cell depends on
    for comp in tok["deps"]:
        rt.pipeline.registry.revoke(comp, "meta:changed", "test model change")
    assert answer_cert.status(rt.db, tok["cert_id"])["status"] == "revoked"
    assert answer_cert.status(rt.db, child)["status"] == "revoked"  # #3 propagation
    fixed = rt.pipeline.run_recalls()
    assert {f["recalled"] for f in fixed} >= {tok["cert_id"]}
    assert answer_cert.status(rt.db, tok["cert_id"])["corrected_by"]
