import { motion } from 'motion/react'
import type { TraceEvent } from '../lib/api'

// Pipeline stages in execution order (docs/06 §3).
export const STAGES: { id: string; label: string }[] = [
  { id: 'S0', label: 'Ingress' },
  { id: 'S1', label: 'Pre-filter' },
  { id: 'S3a', label: 'Break-even' },
  { id: 'S2', label: 'Estimator' },
  { id: 'S3b', label: 'Verify plan' },
  { id: 'S4', label: 'Session' },
  { id: 'S5', label: 'Route + cell' },
  { id: 'S6', label: 'Execute' },
  { id: 'S7', label: 'Verify' },
  { id: 'S8', label: 'Workspace' },
  { id: 'S9', label: 'Accept' },
  { id: 'S10', label: 'Concise' },
  { id: 'S11', label: 'Ledger' },
]

export type StageStatus = 'idle' | 'running' | 'done' | 'skipped' | 'error'

export function stageStatus(events: TraceEvent[]): Record<string, { status: StageStatus; note?: string }> {
  const out: Record<string, { status: StageStatus; note?: string }> = {}
  for (const e of events) {
    if (!e.stage) continue
    if (e.type === 'stage.skip') out[e.stage] = { status: 'skipped', note: String(e.data.reason ?? '') }
    else if (e.type === 'error') out[e.stage] = { status: 'error', note: String(e.data.reason ?? '') }
    else if (out[e.stage]?.status !== 'error') out[e.stage] = { status: 'done', note: out[e.stage]?.note }
  }
  return out
}

const COLORS: Record<StageStatus, string> = {
  idle: 'var(--color-line)',
  running: 'var(--color-gold)',
  done: 'var(--color-gold)',
  skipped: '#3a3a42',
  error: 'var(--color-bad)',
}

export function RouteRail({ events, running }: { events: TraceEvent[]; running: boolean }) {
  const st = stageStatus(events)
  return (
    <ol className="relative flex flex-col gap-1.5" aria-label="Pipeline route">
      <div className="absolute left-[9px] top-2 bottom-2 w-px bg-[var(--color-line)]" aria-hidden />
      {STAGES.map((s, i) => {
        const status: StageStatus = st[s.id]?.status ?? (running ? 'running' : 'idle')
        const note = st[s.id]?.note
        return (
          <motion.li
            key={s.id}
            className="relative flex items-center gap-3"
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.04, duration: 0.25 }}
            title={note}
          >
            <motion.span
              className="relative z-10 grid h-[19px] w-[19px] place-items-center rounded-full border"
              style={{ borderColor: COLORS[status], background: status === 'done' ? COLORS[status] : 'var(--color-surface-1)' }}
              animate={
                status === 'running'
                  ? { boxShadow: ['0 0 0px rgba(212,175,55,0)', '0 0 14px rgba(212,175,55,.7)', '0 0 0px rgba(212,175,55,0)'] }
                  : { boxShadow: '0 0 0px rgba(0,0,0,0)' }
              }
              transition={status === 'running' ? { repeat: Infinity, duration: 1.2, delay: i * 0.08 } : { duration: 0.2 }}
            >
              {status === 'done' && <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-bg)]" />}
              {status === 'error' && <span className="text-[10px] font-bold text-[var(--color-bad)]">!</span>}
            </motion.span>
            <span className="num w-9 text-[11px] text-[var(--color-dim)]">{s.id}</span>
            <span
              className={`text-[13px] ${status === 'skipped' ? 'text-[#5a5a63] line-through decoration-[#3a3a42]' : 'text-[var(--color-text)]'}`}
            >
              {s.label}
            </span>
            {status === 'skipped' && note && (
              <span className="ml-auto truncate text-[11px] text-[#5a5a63] max-w-[45%]">{note}</span>
            )}
          </motion.li>
        )
      })}
    </ol>
  )
}
