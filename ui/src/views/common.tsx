import { motion } from 'motion/react'
import type { ReactNode } from 'react'

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-8">
      <div className="mx-auto max-w-6xl">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-[22px] font-semibold text-[var(--color-gold)]">{title}</h1>
            {subtitle && <p className="mt-1 max-w-2xl text-[13px] text-[var(--color-dim)]">{subtitle}</p>}
          </div>
          {actions}
        </div>
        {children}
      </div>
    </div>
  )
}

export function Card({ title, children, className = '' }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className={`rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface-1)] p-4 ${className}`}
    >
      {title && <h2 className="mb-3 text-[12px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">{title}</h2>}
      {children}
    </motion.section>
  )
}

export function StatTile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface-1)] px-4 py-3" title={hint}>
      <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--color-dim)]">{label}</div>
      <div className="num mt-1 text-[22px] font-semibold text-[var(--color-text)]">{value}</div>
    </div>
  )
}

export function Loading({ what }: { what: string }) {
  return <div className="py-16 text-center text-[13px] text-[var(--color-dim)]">Loading {what}…</div>
}

export function ErrorBox({ error }: { error: string }) {
  return (
    <div role="alert" className="rounded-[10px] border border-[var(--color-bad)] px-3 py-2 text-[13px] text-[var(--color-bad)]">
      {error}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="py-12 text-center text-[13px] text-[var(--color-dim)]">{children}</div>
}

export const STATE_COLOR: Record<string, string> = {
  CERTIFIED: 'var(--color-ok)',
  PROVISIONAL: 'var(--color-warn)',
  UNCERTIFIED: 'var(--color-dim)',
  REVOKED: 'var(--color-bad)',
}
export const STATE_ICON: Record<string, string> = { CERTIFIED: '✓', PROVISIONAL: '~', UNCERTIFIED: '·', REVOKED: '↑' }

export function fmtTs(ts: string): string {
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}
