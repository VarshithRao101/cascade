"""Itemized run report: cost per 1k queries by term, tokens, latency percentiles."""

from __future__ import annotations

from certcascade.storage.db import Database


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    i = min(len(s) - 1, max(0, round(q * (len(s) - 1))))
    return s[i]


def run_summary(db: Database, run_id: str) -> dict:
    n_queries = db.query(
        "SELECT COUNT(DISTINCT query_id) FROM ledger_events WHERE run_id=?", (run_id,))[0][0]
    by_term = {r[0]: float(r[1]) for r in db.query(
        "SELECT cost_term, SUM(cost_usd) FROM ledger_events WHERE run_id=? GROUP BY cost_term "
        "ORDER BY cost_term", (run_id,))}
    tok = db.query(
        "SELECT COALESCE(SUM(tokens_in),0), COALESCE(SUM(tokens_out),0) FROM ledger_events "
        "WHERE run_id=?", (run_id,))[0]
    lat = [float(r[0]) for r in db.query(
        "SELECT SUM(latency_ms) FROM ledger_events WHERE run_id=? GROUP BY query_id", (run_id,))]
    by_exec = {r[0]: (int(r[1]), float(r[2])) for r in db.query(
        "SELECT executor_id, COUNT(*), SUM(cost_usd) FROM ledger_events WHERE run_id=? AND "
        "cost_term='generation' GROUP BY executor_id", (run_id,))}
    total = sum(by_term.values())
    per_1k = (total / n_queries * 1000) if n_queries else 0.0
    overhead = sum(by_term.get(t, 0.0) for t in ("router", "estimator", "verifier"))
    return {
        "run_id": run_id,
        "queries": n_queries,
        "total_usd": total,
        "usd_per_1k": per_1k,
        "by_term_usd": by_term,
        "by_term_per_1k": {
            k: (v / n_queries * 1000 if n_queries else 0.0) for k, v in by_term.items()
        },
        "router_overhead_pct": (100 * overhead / total) if total else 0.0,
        "tokens_in": int(tok[0]),
        "tokens_out": int(tok[1]),
        "latency_p50_ms": _pct(lat, 0.5),
        "latency_p95_ms": _pct(lat, 0.95),
        "generation_calls_by_executor": by_exec,
    }


def format_summary(s: dict) -> str:
    lines = [
        f"Run {s['run_id']}  |  queries={s['queries']}",
        f"Net cost: ${s['total_usd']:.6f} total  |  ${s['usd_per_1k']:.4f} per 1k queries",
        "Cost by term (per 1k queries):",
    ]
    for term, v in s["by_term_per_1k"].items():
        lines.append(f"  {term:<18} ${v:.4f}")
    lines += [
        f"Router overhead: {s['router_overhead_pct']:.2f}% of net cost",
        f"Tokens: in={s['tokens_in']}  out={s['tokens_out']}",
        f"Latency per query: p50={s['latency_p50_ms']:.1f} ms  p95={s['latency_p95_ms']:.1f} ms",
        "Generation calls by executor: "
        + ", ".join(
            f"{k}={c} (${u:.6f})" for k, (c, u) in s["generation_calls_by_executor"].items()
        ),
    ]
    return "\n".join(lines)


SERVING_SETUPS = ("A", "D")


def serving_overview(db: Database, limit_runs: int = 50) -> dict:
    """Ledger dashboard (docs/09 Ledger screen): serving traffic only (setups A/D; label,
    verifier-label and recertification runs are reported separately as `offline_usd`)."""
    runs = [r[0] for r in db.query(
        "SELECT run_id FROM runs WHERE setup IN (?,?) ORDER BY started_at DESC LIMIT ?",
        (*SERVING_SETUPS, limit_runs))]
    offline = {r[0]: float(r[1] or 0) for r in db.query(
        "SELECT r.setup, SUM(l.cost_usd) FROM ledger_events l JOIN runs r ON r.run_id=l.run_id "
        "WHERE r.setup NOT IN (?,?) GROUP BY r.setup", SERVING_SETUPS)}
    if not runs:
        return {"queries": 0, "runs": 0, "offline_usd": offline}
    ph = ",".join("?" * len(runs))
    n = db.query(f"SELECT COUNT(DISTINCT query_id) FROM ledger_events WHERE run_id IN ({ph})",
                 tuple(runs))[0][0]
    by_term = {r[0]: float(r[1]) for r in db.query(
        f"SELECT cost_term, SUM(cost_usd) FROM ledger_events WHERE run_id IN ({ph}) "
        "GROUP BY cost_term", tuple(runs))}
    tok = db.query(f"SELECT COALESCE(SUM(tokens_in),0), COALESCE(SUM(tokens_out),0) FROM "
                   f"ledger_events WHERE run_id IN ({ph})", tuple(runs))[0]
    lat = [float(r[0]) for r in db.query(
        f"SELECT SUM(latency_ms) FROM ledger_events WHERE run_id IN ({ph}) AND cost_term IN "
        "('generation','escalation','failsafe_overhead') GROUP BY query_id", tuple(runs))]
    def share(term: str) -> float:
        k = db.query(f"SELECT COUNT(DISTINCT query_id) FROM ledger_events WHERE run_id IN "
                     f"({ph}) AND cost_term=?", (*runs, term))[0][0]
        return k / n if n else 0.0
    by_exec = {r[0]: int(r[1]) for r in db.query(
        f"SELECT executor_id, COUNT(DISTINCT query_id) FROM ledger_events WHERE run_id IN "
        f"({ph}) AND cost_term IN ('generation','failsafe_overhead') GROUP BY executor_id",
        tuple(runs))}
    total = sum(by_term.values())
    return {
        "runs": len(runs), "queries": n, "total_usd": total,
        "usd_per_1k": total / n * 1000 if n else 0.0,
        "by_term_per_1k": {k: v / n * 1000 for k, v in sorted(by_term.items())} if n else {},
        "tokens_in": int(tok[0]), "tokens_out": int(tok[1]),
        "latency_p50_ms": _pct(lat, 0.5), "latency_p95_ms": _pct(lat, 0.95),
        "escalation_rate": share("escalation"), "verified_rate": share("verifier"),
        "failsafe_rate": share("failsafe_overhead"), "audit_rate": share("audit"),
        "executor_share": {k: v / n for k, v in sorted(by_exec.items())} if n else {},
        "energy": "not measured (API models; local energy arrives with Stage B)",
        "offline_usd": offline,
    }
