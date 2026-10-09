import type { CascadeExt } from '../lib/api'

const STATE_STYLE: Record<string, { color: string; label: string; icon: string }> = {
  CERTIFIED: { color: 'var(--color-ok)', label: 'Certified', icon: '✓' },
  PROVISIONAL: { color: 'var(--color-warn)', label: 'Provisional', icon: '~' },
  UNCERTIFIED: { color: 'var(--color-warn)', label: 'Low assurance', icon: '!' },
  REVOKED: { color: 'var(--color-bad)', label: 'Revoked → fail-safe', icon: '↑' },
}

export function CertBadge({ ext }: { ext: CascadeExt }) {
  const s =
    ext.assurance === 'fallback'
      ? { color: 'var(--color-warn)', label: 'Fallback · strongest model', icon: '↑' }
      : STATE_STYLE[ext.certificate.state] ?? STATE_STYLE.UNCERTIFIED
  const text =
    ext.certificate.state === 'CERTIFIED' && ext.assurance !== 'fallback'
      ? `${s.label} · ε ${ext.certificate.epsilon}`
      : s.label
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px]"
      style={{ borderColor: s.color, color: s.color }}
      title={`cell ${ext.certificate.cell_id} · state ${ext.certificate.state} · ε=${ext.certificate.epsilon} δ=${ext.certificate.delta}`}
      aria-label={`Certificate: ${text}`}
    >
      <span aria-hidden>{s.icon}</span>
      {text}
    </span>
  )
}

export function TierChip({ tier, executor }: { tier: string; executor: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-gold-deep)] px-2 py-0.5 text-[11px] text-[var(--color-gold)]">
      <span className="num font-semibold">{tier}</span>
      <span className="text-[var(--color-dim)]">{executor}</span>
    </span>
  )
}

export function CostChip({ usd, tokensIn, tokensOut }: { usd: number; tokensIn: number; tokensOut: number }) {
  return (
    <span className="num text-[11px] text-[var(--color-dim)]" title="Net cost of this answer (all terms)">
      ${usd.toFixed(6)} · {tokensIn}→{tokensOut} tok
    </span>
  )
}
