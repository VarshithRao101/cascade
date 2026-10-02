import pytest

from certcascade.certificate import SqliteCellRegistry
from certcascade.core.interfaces import CellRegistry
from certcascade.core.types import CellKey, CellState
from certcascade.storage import Database


@pytest.fixture
def reg(tmp_path):
    db = Database(tmp_path / "r.db")
    yield SqliteCellRegistry(db, default_epsilon=0.05, default_delta=0.1)
    db.close()


def _key(ex: str, band: str = "0-3") -> CellKey:
    return CellKey(task_type="math", executor_id=ex, verifier_id="v1", band=band)


def _cert(ex: str, fp: str, band: str = "0-3") -> CellState:
    return CellState(key=_key(ex, band), state="CERTIFIED", epsilon=0.05, delta=0.1,
                     n=300, k=3, p_value=0.01, epoch=1, deps={ex: fp, "v1": "vfp"})


def test_protocol_conformance(reg):
    assert isinstance(reg, CellRegistry)


def test_unknown_cell_is_uncertified(reg):
    s = reg.lookup(_key("t2a"))
    assert s.state == "UNCERTIFIED" and s.epsilon == 0.05 and s.n == 0


def test_upsert_roundtrip(reg):
    reg.upsert(_cert("t2a", "fpA"))
    s = reg.lookup(_key("t2a"))
    assert s.state == "CERTIFIED" and s.deps == {"t2a": "fpA", "v1": "vfp"} and s.k == 3


def test_revoke_only_dependent_cells(reg):
    reg.upsert(_cert("t2a", "fpA", "0-3"))
    reg.upsert(_cert("t2a", "fpA", "3-6"))
    reg.upsert(_cert("t3a", "fpZ"))
    revoked = reg.revoke("t2a", "fpB", "fingerprint changed")
    assert sorted(revoked) == ["math|t2a|v1|0-3", "math|t2a|v1|3-6"]
    assert reg.lookup(_key("t3a")).state == "CERTIFIED"
    assert reg.lookup(_key("t2a")).state == "REVOKED"
    ev = reg.db.query("SELECT component, old_fp, new_fp, cells_revoked FROM change_events")[0]
    assert tuple(ev) == ("t2a", "fpA", "fpB", 2)
    hist = reg.db.query("SELECT COUNT(*) FROM cert_history WHERE new_state='REVOKED'")[0][0]
    assert hist == 2


def test_same_fingerprint_does_not_revoke(reg):
    reg.upsert(_cert("t2a", "fpA"))
    assert reg.revoke("t2a", "fpA", "probe") == []
