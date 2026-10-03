import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { ledgerOverview, type LedgerOverview } from '../lib/api'
import { Card, Empty, ErrorBox, Loading, Page, StatTile } from './common'

const pct = (x?: number) => (x == null ? '—' : `${(x * 100).toFixed(1)}%`)

// Ledger screen (docs/09 §6): net cost per 1k queries by term, tokens, latency, rates.
// Every cost term the system pays is listed; nothing is hidden in "overhead".
export function Ledger() {
  const [d, setD] = useState<LedgerOverview | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const load = () => {
    ledgerOverview().then(setD).catch((e) => setErr(String(e)))
  }
  useEffect(load, [])
  const terms = Object.entries(d?.by_term_per_1k ?? {}).sort((a, b) => b[1] - a[1])
  const max = Math.max(1e-12, ...terms.map(([, v]) => v))

  return (
    <Page
      title="Ledger"
      subtitle="Net cost of serving traffic (setups A/D), every term counted: router, estimator, generation, verifiers, escalations, fail-safe, audits, cache loss. Labeling and recertification are offline costs, listed separately."
      actions={
        <button onClick={load} className="rounded-[8px] border border-[var(--color-gold-deep)] px-3 py-1 text-[12px] text-[var(--color-gold)] hover:bg-[var(--color-surface-2)]">
          Refresh
        </button>
      }
    >
      {err && <ErrorBox error={err} />}
      {!d && !err && <Loading what="ledger" />}
      {d && d.queries === 0 && <Empty>No served queries yet.</Empty>}
      {d && d.queries > 0 && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatTile label="$ per 1k queries" value={`$${(d.usd_per_1k ?? 0).toFixed(4)}`} hint="all cost terms" />
            <StatTile label="queries" value={String(d.queries)} hint={`${d.runs} runs`} />
            <StatTile label="latency p50 / p95" value={`${Math.round(d.latency_p50_ms ?? 0)} / ${Math.round(d.latency_p95_ms ?? 0)} ms`} hint="model time per query" />
            <StatTile label="tokens in → out" value={`${d.tokens_in} → ${d.tokens_out}`} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Cost per 1k queries, by term">
              <ul className="space-y-2">
                {terms.map(([k, v], i) => (
                  <li key={k} className="text-[12px]">
                    <div className="flex justify-between">
                      <span>{k}</span>
                      <span className="num text-[var(--color-dim)]">${v.toFixed(5)}</span>
                    </div>
                    <div className="mt-1 h-1.5 rounded-full bg-[var(--color-surface-2)]">
                      <motion.div
                        className="h-1.5 rounded-full bg-[var(--color-gold)]"
                        initial={{ width: 0 }}
                        animate={{ width: `${(v / max) * 100}%` }}
                        transition={{ delay: i * 0.05, duration: 0.5 }}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
            <Card title="Behaviour">
              <dl className="grid grid-cols-2 gap-y-2 text-[13px]">
                <dt className="text-[var(--color-dim)]">verified (N1)</dt>
                <dd className="num text-right">{pct(d.verified_rate)}</dd>
                <dt className="text-[var(--color-dim)]">escalated</dt>
                <dd className="num text-right">{pct(d.escalation_rate)}</dd>
                <dt className="text-[var(--color-dim)]">fail-safe (N5)</dt>
                <dd className="num text-right">{pct(d.failsafe_rate)}</dd>
                <dt className="text-[var(--color-dim)]">audited (N5)</dt>
                <dd className="num text-right">{pct(d.audit_rate)}</dd>
              </dl>
              <h3 className="mb-2 mt-4 text-[11px] uppercase tracking-[0.14em] text-[var(--color-dim)]">answered by</h3>
              <ul className="space-y-1 text-[12px]">
                {Object.entries(d.executor_share ?? {}).map(([k, v]) => (
                  <li key={k} className="flex justify-between">
                    <span>{k}</span>
                    <span className="num text-[var(--color-dim)]">{pct(v)}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-[11px] text-[var(--color-dim)]">Energy: {d.energy}</p>
            </Card>
          </div>
          {Object.keys(d.offline_usd).length > 0 && (
            <Card title="Offline costs (not per query)">
              <ul className="flex flex-wrap gap-4 text-[12px]">
                {Object.entries(d.offline_usd).map(([k, v]) => (
                  <li key={k}>
                    {k}: <span className="num text-[var(--color-dim)]">${v.toFixed(4)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}
    </Page>
  )
}
