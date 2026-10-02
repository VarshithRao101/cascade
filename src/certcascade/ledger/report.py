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
