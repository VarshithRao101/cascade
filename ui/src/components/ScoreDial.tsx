import { motion } from 'motion/react'

// 0–10 difficulty gauge (docs/09 §4). Score is null until the estimator exists (P2).
export function ScoreDial({ score, uncertainty, task }: { score: number | null; uncertainty?: number; task?: string }) {
  const r = 70
  const cx = 90
  const cy = 86
  const angle = (s: number) => Math.PI * (1 - s / 10)
  const pt = (s: number, rad = r) => [cx + rad * Math.cos(angle(s)), cy - rad * Math.sin(angle(s))]
  const arc = (a: number, b: number) => {
    const [x1, y1] = pt(a)
    const [x2, y2] = pt(b)
    return `M ${x1} ${y1} A ${r} ${r} 0 0 1 ${x2} ${y2}`
  }
  const bands = [
    { a: 0, b: 3.3, c: '#2f2a1a' },
    { a: 3.3, b: 6.6, c: '#4a3c15' },
    { a: 6.6, b: 10, c: '#6b5419' },
  ]
  const s = score ?? 0
  const [nx, ny] = pt(s, r - 14)
  return (
    <figure className="flex flex-col items-center" aria-label={score == null ? 'Score not available' : `Score ${score.toFixed(2)} of 10`}>
      <svg viewBox="0 0 180 100" className="w-full max-w-[220px]">
        {bands.map((b) => (
          <path key={b.a} d={arc(b.a, b.b)} stroke={b.c} strokeWidth={12} fill="none" />
        ))}
        {score != null && uncertainty != null && uncertainty > 0 && (
          <path d={arc(Math.max(0, s - uncertainty), Math.min(10, s + uncertainty))} stroke="rgba(245,197,66,.35)" strokeWidth={12} fill="none" />
        )}
        {[0, 2, 4, 6, 8, 10].map((t) => {
          const [x, y] = pt(t, r + 10)
          return (
            <text key={t} x={x} y={y + 3} textAnchor="middle" className="num" fontSize="8" fill="#9a9aa2">
              {t}
            </text>
          )
        })}
        {score != null && (
          <motion.line
            x1={cx}
            y1={cy}
            initial={{ x2: cx - (r - 14), y2: cy }}
            animate={{ x2: nx, y2: ny }}
            transition={{ type: 'spring', stiffness: 120, damping: 14 }}
            stroke="#f5c542"
            strokeWidth={3}
            strokeLinecap="round"
          />
        )}
        <circle cx={cx} cy={cy} r={5} fill="#d4af37" />
      </svg>
      <figcaption className="num -mt-1 text-2xl font-semibold text-[var(--color-gold-bright)]">
        {score == null ? '—' : score.toFixed(2)}
      </figcaption>
      <span className="text-[11px] text-[var(--color-dim)]">
        {score == null ? 'no estimate (strong-only profile)' : `± ${uncertainty?.toFixed(2)} · ${task ?? ''}`}
      </span>
    </figure>
  )
}
