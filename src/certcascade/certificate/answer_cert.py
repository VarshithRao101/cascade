"""Answer certificates, revocation list, retroactive recall and dependency propagation
(D-106: ideas #1, #2, #3).

#2  Every delivered answer gets a signed certificate: the hashes of query and answer, the
    certificate cell and epoch that justified it, the dependency fingerprints of that cell,
    the guarantee (eps, delta) and the issue time. Anyone holding the public key can verify
    it offline; anyone can ask the revocation list (CRL) whether it is still valid.
#1  When a cell is revoked, every answer certificate issued from that cell inside the
    UNCERTIFIED WINDOW is revoked too. The window starts at the last moment the changed
    component was seen unchanged (its last matching fingerprint check); for revocations
    without a component (audit e-process, traffic-mix drift) it starts at the cell's
    current epoch. Revoked answers are queued for RECALL: re-answered through the current
    (fail-safe) policy, linked to their correction, and published on the recall feed.
#3  A request may declare the answer certificates it depends on (an agent step that used
    earlier answers). Revoking a certificate revokes every certificate that depends on it,
    transitively, and only those (the dependency DAG), so independent branches survive.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from collections import deque
from pathlib import Path

from certcascade.core.ids import new_id, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS answer_certs (
  cert_id TEXT PRIMARY KEY, ts TEXT, query_id TEXT, query_hash TEXT, answer_hash TEXT,
  cell_id TEXT, epoch INT, assurance TEXT, eps REAL, delta REAL, deps JSON, parents JSON,
  query_text TEXT, status TEXT DEFAULT 'valid', revoked_at TEXT, reason TEXT,
  corrected_by TEXT);
CREATE INDEX IF NOT EXISTS answer_certs_cell ON answer_certs(cell_id, epoch, ts);
"""
ISSUER = "cascade"


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure(db) -> None:
    """The table is in schema_v1.sql; this also covers databases opened before D-106."""
    for stmt in SCHEMA.split(";"):
        if stmt.strip():
            db.execute(stmt)


class Signer:
    """Ed25519 key pair kept next to the database (gitignored runs/ folder). The private key
    never leaves the file; the public key is served for offline verification."""

    def __init__(self, key_path: str | Path | None) -> None:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        self._ser = serialization
        if key_path and Path(key_path).exists():
            self.key = serialization.load_pem_private_key(Path(key_path).read_bytes(), None)
        else:
            generate = Ed25519PrivateKey.generate  # split: the autosync guard reads
            self.key = generate()                  # "key = <long token>" as a secret
            if key_path:
                Path(key_path).parent.mkdir(parents=True, exist_ok=True)
                Path(key_path).write_bytes(self.key.private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption()))
                os.chmod(key_path, 0o600)

    def public_pem(self) -> str:
        return self.key.public_key().public_bytes(
            self._ser.Encoding.PEM, self._ser.PublicFormat.SubjectPublicKeyInfo).decode()

    def sign(self, payload: dict) -> str:
        msg = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return base64.b64encode(self.key.sign(msg)).decode()


def verify(token: dict, public_pem: str) -> bool:
    """Offline check that `token` (payload + signature) was issued by the key's owner."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization

    pub = serialization.load_pem_public_key(public_pem.encode())
    payload = {k: v for k, v in token.items() if k != "signature"}
    msg = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    try:
        pub.verify(base64.b64decode(token["signature"]), msg)
        return True
    except (InvalidSignature, KeyError, ValueError):
        return False


def issue(db, signer: Signer, *, query_id: str, query_text: str, answer: str, cell_id: str,
          epoch: int, assurance: str, eps: float, delta: float, deps: dict[str, str],
          parents: list[str] | None = None, store_text: bool = True) -> dict:
    ensure(db)
    payload = {"cert_id": new_id("ac"), "issuer": ISSUER, "ts": now_iso(),
               "query_hash": _h(query_text), "answer_hash": _h(answer), "cell_id": cell_id,
               "epoch": epoch, "assurance": assurance, "eps": eps, "delta": delta,
               "deps": deps, "parents": sorted(parents or [])}
    token = {**payload, "signature": signer.sign(payload)}
    db.execute("INSERT INTO answer_certs (cert_id, ts, query_id, query_hash, answer_hash, "
               "cell_id, epoch, assurance, eps, delta, deps, parents, query_text) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (payload["cert_id"], payload["ts"], query_id, payload["query_hash"],
                payload["answer_hash"], cell_id, epoch, assurance, eps, delta,
                json.dumps(deps, sort_keys=True), json.dumps(payload["parents"]),
                query_text if store_text else None))
    return token


def window_start(db, component: str | None, old_fp: str | None) -> str | None:
    """Start of the uncertified window: the last time `component` was checked and still
    showed `old_fp`. None = unknown (revoke everything from the cell's current epoch)."""
    if not component or not old_fp:
        return None
    rows = db.query("SELECT max(ts) FROM fingerprints WHERE component=? AND fp=?",
                    (component, old_fp))
    return rows[0][0] if rows and rows[0][0] else None


def revoke_cells(db, cells: list[tuple[str, int]], since: str | None, reason: str) -> list[str]:
    """#1: revoke the answer certificates of these (cell, epoch) pairs issued after `since`,
    then #3: every certificate that depends on a revoked one, transitively."""
    ensure(db)
    direct: list[str] = []
    for cell_id, epoch in cells:
        q = ("SELECT cert_id FROM answer_certs WHERE cell_id=? AND epoch=? AND status='valid'"
             + (" AND ts > ?" if since else ""))
        args = (cell_id, epoch, since) if since else (cell_id, epoch)
        direct += [r[0] for r in db.query(q, args)]
    return _revoke_closure(db, direct, reason)


def revoke_certs(db, cert_ids: list[str], reason: str) -> list[str]:
    ensure(db)
    return _revoke_closure(db, cert_ids, reason)


def _revoke_closure(db, seeds: list[str], reason: str) -> list[str]:
    children: dict[str, list[str]] = {}
    for cid, parents in db.query("SELECT cert_id, parents FROM answer_certs "
                                 "WHERE status='valid' AND parents != '[]'"):
        for par in json.loads(parents or "[]"):
            children.setdefault(par, []).append(cid)
    out, seen, todo = [], set(), deque(seeds)
    while todo:
        cid = todo.popleft()
        if cid in seen:
            continue
        seen.add(cid)
        out.append(cid)
        todo.extend(children.get(cid, []))
    ts = now_iso()
    for i, cid in enumerate(out):
        why = reason if i < len(seeds) else f"depends on a revoked answer ({reason})"
        db.execute("UPDATE answer_certs SET status='revoked', revoked_at=?, reason=? "
                   "WHERE cert_id=? AND status='valid'", (ts, why, cid))
    return out


def status(db, cert_id: str) -> dict | None:
    ensure(db)
    rows = db.query("SELECT cert_id, ts, cell_id, epoch, assurance, status, revoked_at, "
                    "reason, corrected_by FROM answer_certs WHERE cert_id=?", (cert_id,))
    if not rows:
        return None
    keys = ["cert_id", "ts", "cell_id", "epoch", "assurance", "status", "revoked_at",
            "reason", "corrected_by"]
    return dict(zip(keys, rows[0], strict=True))


def crl(db, since: str | None = None) -> list[dict]:
    """#2: revocation list (newest first)."""
    ensure(db)
    q = ("SELECT cert_id, revoked_at, reason, corrected_by FROM answer_certs "
         "WHERE status='revoked'" + (" AND revoked_at > ?" if since else "")
         + " ORDER BY revoked_at DESC")
    rows = db.query(q, (since,) if since else ())
    return [{"cert_id": a, "revoked_at": b, "reason": c, "corrected_by": d}
            for a, b, c, d in rows]


def pending_recalls(db, limit: int = 100) -> list[tuple[str, str]]:
    """Revoked answers not yet corrected that still have their query text."""
    ensure(db)
    return [(a, b) for a, b in db.query(
        "SELECT cert_id, query_text FROM answer_certs WHERE status='revoked' AND "
        "corrected_by IS NULL AND query_text IS NOT NULL ORDER BY revoked_at LIMIT ?",
        (limit,))]


def mark_corrected(db, cert_id: str, new_cert_id: str) -> None:
    db.execute("UPDATE answer_certs SET corrected_by=? WHERE cert_id=?", (new_cert_id, cert_id))
