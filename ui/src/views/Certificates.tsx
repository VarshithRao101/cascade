import { motion } from 'motion/react'
import { useEffect, useMemo, useState } from 'react'
import { cells as fetchCells, events as fetchEvents, type Cell, type EventsResult } from '../lib/api'
import { Card, Empty, ErrorBox, Loading, Page, STATE_COLOR, STATE_ICON, fmtTs } from './common'

// Certificates screen (docs/09 §6): grid of cells (task × executor), colored by state, with
// drill-down (n, k, p, epoch, dependencies) and the N5 change-event timeline.
export function Certificates() {
  const [cells, setCells] = useState<Cell[] | null>(null)
  const [ev, setEv] = useState<EventsResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [showRetired, setShowRetired] = useState(false)
  const [sel, setSel] = useState<Cell | null>(null)

  const load = () => {
    Promise.all([fetchCells(), fetchEvents()])
      .then(([c, e]) => {
        setCells(c)
        setEv(e)
      })
      .catch((e) => setErr(String(e)))
  }
  useEffect(load, [])

  const shown = useMemo(() => {
    if (!cells) return []
    // Cells of policy versions that no longer serve traffic belong to older calibrations.
    const live = new Set(cells.filter((c) => c.state !== 'REVOKED').map((c) => c.deps.policy))
    return cells.filter(
      (c) =>
        showRetired ||
        c.state !== 'REVOKED' ||
        (live.size > 0 && live.has(c.deps.policy) && !(c.revoke_reason ?? '').startsWith('superseded')),
    )
  }, [cells, showRetired])
  const tasks = useMemo(() => [...new Set(shown.map((c) => c.key.task_type))].sort(), [shown])
  const counts = useMemo(() => {
    const out: Record<string, number> = {}
    for (const c of shown) out[c.state] = (out[c.state] ?? 0) + 1
    return out
  }, [shown])

  return (
    <Page
      title="Certificates"
      subtitle="Each cell certifies excess error ≤ ε with probability ≥ 1−δ for the traffic it serves. A change in any dependency revokes it; traffic then fails safe to the cheapest certified cell above."
      actions={
        <div className="flex items-center gap-3 text-[12px]">
          <label className="flex items-center gap-1.5 text-[var(--color-dim)]">
            <input type="checkbox" checked={showRetired} onChange={(e) => setShowRetired(e.target.checked)} className="accent-[var(--color-gold)]" />
            show superseded
          </label>
          <button onClick={load} className="rounded-[8px] border border-[var(--color-gold-deep)] px-3 py-1 text-[var(--color-gold)] hover:bg-[var(--color-surface-2)]">
            Refresh
          </button>
        </div>
      }
    >
      {err && <ErrorBox error={err} />}
      {!cells && !err && <Loading what="certificates" />}
      {cells && shown.length === 0 && <Empty>No certificate cells yet. Run <code className="num">cascade calibrate</code> first.</Empty>}
      {cells && shown.length > 0 && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2" aria-label="Cell counts by state">
              {Object.entries(counts).map(([s, n]) => (
                <span key={s} className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[12px]" style={{ borderColor: STATE_COLOR[s], color: STATE_COLOR[s] }}>
                  <span aria-hidden>{STATE_ICON[s]}</span>
                  {s.toLowerCase()} <span className="num">{n}</span>
                </span>
              ))}
            </div>
            {tasks.map((task) => (
              <Card key={task} title={task}>
                <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-2">
                  {shown
                    .filter((c) => c.key.task_type === task)
                    .map((c, i) => (
                      <motion.button
                        key={`${c.key.executor_id}|${c.key.verifier_id}|${c.key.band}`}
                        initial={{ opacity: 0, scale: 0.96 }}
                        animate={{ opacity: 1, scale: 1 }}
                        transition={{ delay: i * 0.03 }}
                        onClick={() => setSel(c)}
                        className={`rounded-[10px] border bg-[var(--color-surface-2)] px-3 py-2 text-left transition hover:brightness-110 ${sel === c ? 'glow' : ''}`}
                        style={{ borderColor: STATE_COLOR[c.state] }}
                        aria-label={`${task} ${c.key.executor_id} band ${c.key.band}: ${c.state}`}
                      >
                        <div className="flex items-center justify-between gap-2 text-[12px]">
                          <span className="truncate font-semibold">{c.key.executor_id}</span>
                          <span style={{ color: STATE_COLOR[c.state] }} aria-hidden>
                            {STATE_ICON[c.state]}
                          </span>
                        </div>
                        <div className="num mt-0.5 text-[11px] text-[var(--color-dim)]">score {c.key.band}</div>
                        <div className="mt-0.5 truncate text-[11px] text-[var(--color-dim)]">
                          {c.key.verifier_id === 'none' ? 'route only' : `verify: ${c.key.verifier_id}`}
                        </div>
                      </motion.button>
                    ))}
                </div>
              </Card>
            ))}
          </div>

          <div className="space-y-4">
            <Card title="Cell detail">
              {!sel ? (
                <div className="text-[13px] text-[var(--color-dim)]">Select a cell.</div>
              ) : (
                <dl className="grid grid-cols-[90px_1fr] gap-x-2 gap-y-1 text-[12px]">
                  <dt className="text-[var(--color-dim)]">state</dt>
                  <dd style={{ color: STATE_COLOR[sel.state] }}>{sel.state}</dd>
                  <dt className="text-[var(--color-dim)]">ε / δ</dt>
                  <dd className="num">
                    {sel.epsilon} / {sel.delta.toFixed(4)}
                  </dd>
                  <dt className="text-[var(--color-dim)]">evidence</dt>
                  <dd className="num">
                    n={sel.n} k={sel.k} p={sel.p_value?.toFixed(4) ?? '—'}
                  </dd>
                  <dt className="text-[var(--color-dim)]">epoch</dt>
                  <dd className="num">{sel.epoch}</dd>
                  {sel.revoke_reason && (
                    <>
                      <dt className="text-[var(--color-dim)]">reason</dt>
                      <dd className="text-[var(--color-bad)]">{sel.revoke_reason}</dd>
                    </>
                  )}
                  <dt className="col-span-2 mt-2 text-[var(--color-dim)]">depends on</dt>
                  {Object.entries(sel.deps).map(([k, v]) => (
                    <div key={k} className="col-span-2 flex justify-between gap-2">
                      <span>{k}</span>
                      <span className="num truncate text-[var(--color-dim)]" title={v}>
                        {v.length > 18 ? v.slice(0, 18) + '…' : v}
                      </span>
                    </div>
                  ))}
                </dl>
              )}
            </Card>
            <Card title="Change events (N5)">
              {!ev || ev.changes.length === 0 ? (
                <div className="text-[13px] text-[var(--color-dim)]">No change events yet.</div>
              ) : (
                <ol className="relative space-y-2.5 border-l border-[var(--color-line)] pl-3">
                  {ev.changes.slice(0, 25).map((c, i) => (
                    <li key={i} className="text-[12px]">
                      <span className="absolute -left-[4.5px] mt-1.5 h-2 w-2 rounded-full bg-[var(--color-gold)]" aria-hidden />
                      <div className="flex justify-between gap-2">
                        <span className="font-semibold">{c.kind}</span>
                        <span className="text-[var(--color-dim)]">{fmtTs(c.ts)}</span>
                      </div>
                      <div className="truncate text-[var(--color-dim)]">
                        {c.component} · revoked <span className="num">{c.cells_revoked}</span>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
          </div>
        </div>
      )}
    </Page>
  )
}
