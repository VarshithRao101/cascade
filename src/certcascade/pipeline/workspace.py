"""S8 workspace (docs/06 §3): artifacts with provenance and trust levels.

Every attempt in a request is stored as an artifact:
  trust = "verified"   a paired verifier passed it
          "rejected"   a verifier failed it (kept for provenance; never reused)
          "delivered"  delivered without a check (route-only cell, or the strongest)
parent_ids chains an escalated answer to the attempt it replaced.

Reuse (flag ws.reuse): an identical request (same profile, messages, detail flag) gets the
previously DELIVERED answer back without a model call, but only while the policy version and
the delivering executor's fingerprint are unchanged and the TTL has not expired. A model swap
or recalibration therefore invalidates the cache, exactly like it revokes certificate cells
(N5). Nothing is stored or reused when settings.log_content is false (privacy, docs/22 §4).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from certcascade.core.ids import new_id, now_iso, sha
from certcascade.storage.db import Database

REUSABLE = ("verified", "delivered")


def request_hash(profile: str, messages: list, detailed: bool) -> str:
    body = json.dumps([profile, detailed, [(m.role, m.content) for m in messages]])
    return sha(body, 24)


class Workspace:
    def __init__(self, db: Database, ttl_s: int = 86400, enabled: bool = True) -> None:
        self.db = db
        self.ttl_s = ttl_s
        self.enabled = enabled

    def put(self, run_id: str, query_id: str, input_hash: str, content: dict, producer: str,
            trust: str, verified: bool, parents: list[str] | None = None,
            artifact_type: str = "answer") -> str | None:
        if not self.enabled:
            return None
        aid = new_id("art")
        self.db.execute(
            "INSERT INTO artifacts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, run_id, query_id, artifact_type, json.dumps(content), producer, input_hash,
             trust, int(verified), now_iso(), self.ttl_s, json.dumps(parents or [])))
        return aid

    def lookup(self, input_hash: str, policy_version: str,
               fingerprints: dict[str, str]) -> dict | None:
        """Most recent reusable delivered answer for this exact request, or None."""
        if not self.enabled:
            return None
        rows = self.db.query(
            "SELECT id, content, producer, created_at, ttl_s FROM artifacts WHERE input_hash=? "
            "AND artifact_type='answer' AND trust IN ('verified','delivered') "
            "ORDER BY created_at DESC LIMIT 5", (input_hash,))
        now = datetime.now(UTC)
        for aid, content, producer, created, ttl in rows:
            c = json.loads(content)
            age = (now - datetime.fromisoformat(created)).total_seconds()
            if age > (ttl or 0):
                continue
            if c.get("policy_version") != policy_version:
                continue
            if fingerprints.get(c.get("executor_id", "")) != c.get("executor_fp"):
                continue
            c["artifact_id"] = aid
            return c
        return None
