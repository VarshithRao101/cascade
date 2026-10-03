import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { CertBadge, CostChip, TierChip } from './components/Badges'
import { RouteRail } from './components/RouteRail'
import { ScoreDial } from './components/ScoreDial'
import { chat, health, models, modelsConfig, trace, type ChatMsg, type ChatResult, type Health, type TraceEvent } from './lib/api'
import { Certificates } from './views/Certificates'
import { Ledger } from './views/Ledger'
import { Models } from './views/Models'
import { Settings } from './views/Settings'

type View = 'chat' | 'certificates' | 'ledger' | 'models' | 'settings'
const VIEWS: { id: View; label: string }[] = [
  { id: 'chat', label: 'Chat' },
  { id: 'certificates', label: 'Certificates' },
  { id: 'ledger', label: 'Ledger' },
  { id: 'models', label: 'Models & Tiers' },
  { id: 'settings', label: 'Settings' },
]

function lengthOf(events?: TraceEvent[]): string | null {
  const e = events?.find((x) => x.type === 'concise.final')
  return e && e.data.length_class ? String(e.data.length_class) : null
}

function estimateOf(events?: TraceEvent[]): { score: number; u: number; task: string } | null {
  const e = events?.find((x) => x.type === 'estimate')
  return e ? { score: Number(e.data.score), u: Number(e.data.u), task: String(e.data.task) } : null
}

// N1 verify-and-escalate steps for the Route inspector (S7 trace events).
function VerifyTrail({ events }: { events: TraceEvent[] }) {
  const steps = events.filter((e) => e.type === 'verify.result' || e.type === 'escalate')
  if (!steps.length) return null
  return (
    <div className="rounded-[10px] border border-[var(--color-line)] px-3 py-2.5" aria-label="Verification">
      <div className="mb-1.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">Verification</div>
      <ol className="flex flex-col gap-1 text-[12px]">
        {steps.map((e, i) =>
          e.type === 'verify.result' ? (
            <motion.li key={i} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }} className="flex justify-between gap-2">
              <span className="truncate text-[var(--color-dim)]">
                {String(e.data.verifier)} on {String(e.data.executor)}
              </span>
              <span className={e.data.passed ? 'text-[var(--color-gold-bright)]' : 'text-[var(--color-bad)]'}>
                {e.data.passed ? 'PASS' : e.data.applicable === false ? 'N/A' : 'FAIL'}
              </span>
            </motion.li>
          ) : (
            <motion.li key={i} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }} className="text-[var(--color-dim)]">
              escalated to <span className="text-[var(--color-text)]">{String(e.data.to_executor)}</span>
            </motion.li>
          ),
        )}
      </ol>
    </div>
  )
}

interface Turn {
  id: string
  user: string
  result?: ChatResult
  events: TraceEvent[]
  error?: string
}

function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#121214" stroke="#2a2a30" />
        <motion.path
          d="M7 9h18M10 16h12M13 23h6"
          stroke="#D4AF37"
          strokeWidth={3}
          strokeLinecap="round"
          fill="none"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 1.2, ease: 'easeInOut' }}
        />
      </svg>
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-[0.18em] text-[var(--color-gold)]">CASCADE</div>
        <div className="text-[10px] uppercase tracking-[0.2em] text-[var(--color-dim)]">Studio</div>
      </div>
    </div>
  )
}

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [detailed, setDetailed] = useState(false)
  const [profile, setProfile] = useState('cascade')
  const [profiles, setProfiles] = useState<string[]>(['cascade'])
  const [selected, setSelected] = useState<string | null>(null)
  const [srv, setSrv] = useState<Health | null>(null)
  const [srvErr, setSrvErr] = useState<string | null>(null)
  // One CASCADE session per conversation (N2 session routing); renewed by "New session".
  const [sessionId, setSessionId] = useState(() => 'ui-' + Math.random().toString(36).slice(2, 10))
  const endRef = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<View>('chat')
  const [missingKeys, setMissingKeys] = useState<string[]>([])

  useEffect(() => {
    health().then(setSrv).catch((e) => setSrvErr(String(e)))
    models().then(setProfiles).catch(() => undefined)
    // Onboarding: a real provider without a key -> prompt to add it (never shown back).
    modelsConfig()
      .then((c) => setMissingKeys(Object.entries(c.keys).filter(([, v]) => v === 'missing').map(([k]) => k)))
      .catch(() => undefined)
  }, [view])
  useEffect(() => {
    // Braces matter: scrollIntoView may return a Promise, and an effect must not return one.
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns])

  const current = turns.find((t) => t.id === selected) ?? turns[turns.length - 1]
  const mockMode = srv?.executor_kinds && Object.values(srv.executor_kinds).every((k) => k === 'mock')

  async function send() {
    const text = input.trim()
    if (!text || busy) return
    const id = crypto.randomUUID()
    const history: ChatMsg[] = turns.flatMap((t) =>
      t.result ? [{ role: 'user' as const, content: t.user }, { role: 'assistant' as const, content: t.result.text }] : [],
    )
    setTurns((ts) => [...ts, { id, user: text, events: [] }])
    setSelected(id)
    setInput('')
    setBusy(true)
    try {
      const result = await chat([...history, { role: 'user', content: text }], profile, detailed, sessionId)
      const events = await trace(result.cascade.trace_id).catch(() => [])
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, result, events } : t)))
    } catch (e) {
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, error: String(e) } : t)))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid h-full grid-cols-1 md:grid-cols-[minmax(0,1fr)_340px] lg:grid-cols-[230px_minmax(0,1fr)_340px]">
      {/* Sidebar */}
      <aside className="hidden flex-col gap-6 border-r border-[var(--color-line)] bg-[var(--color-surface-1)] p-5 lg:flex">
        <Logo />
        <button
          className="rounded-[10px] border border-[var(--color-gold-deep)] px-3 py-2 text-left text-[13px] text-[var(--color-gold)] transition hover:bg-[var(--color-surface-2)]"
          onClick={() => {
            setTurns([])
            setSelected(null)
            setSessionId('ui-' + Math.random().toString(36).slice(2, 10))
            setView('chat')
          }}
        >
          + New session
        </button>
        <nav aria-label="Screens" className="flex flex-col gap-1">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              onClick={() => setView(v.id)}
              aria-current={view === v.id ? 'page' : undefined}
              className={`rounded-[8px] px-3 py-1.5 text-left text-[13px] transition ${
                view === v.id ? 'bg-[var(--color-surface-2)] text-[var(--color-gold)]' : 'text-[var(--color-dim)] hover:text-[var(--color-text)]'
              }`}
            >
              {v.label}
            </button>
          ))}
        </nav>
        <div className="mt-auto space-y-1 text-[11px] text-[var(--color-dim)]">
          <div>
            Server:{' '}
            {srv ? <span className="text-[var(--color-ok)]">online · v{srv.version}</span> : <span className="text-[var(--color-bad)]">{srvErr ? 'offline' : '…'}</span>}
          </div>
          {srv && <div className="num truncate">run {srv.run_id}</div>}
        </div>
      </aside>

      {view !== 'chat' && (
        <div className="flex min-h-0 flex-col md:col-span-2">
          <MobileNav view={view} setView={setView} />
          {view === 'certificates' && <Certificates />}
          {view === 'ledger' && <Ledger />}
          {view === 'models' && <Models />}
          {view === 'settings' && <Settings />}
        </div>
      )}
      {view === 'chat' && (
      <>
      {/* Chat */}
      <main className="flex min-h-0 flex-col">
        <MobileNav view={view} setView={setView} />
        {missingKeys.length > 0 && (
          <button
            onClick={() => setView('models')}
            className="border-b border-[var(--color-gold-deep)] bg-[#1a160a] px-4 py-1.5 text-center text-[12px] text-[var(--color-gold)]"
          >
            Add your API key ({missingKeys.join(', ')}) to use real models →
          </button>
        )}
        {mockMode && (
          <div className="border-b border-[var(--color-gold-deep)] bg-[#1a160a] px-4 py-1.5 text-center text-[12px] text-[var(--color-warn)]">
            Mock mode: answers come from offline mock models (no API key configured yet).
          </div>
        )}
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-6 sm:px-8">
          {turns.length === 0 && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mx-auto mt-[12vh] max-w-md text-center">
              <div className="text-3xl font-semibold text-[var(--color-gold)]">Ask anything.</div>
              <p className="mt-3 text-[14px] text-[var(--color-dim)]">
                Every request is routed, verified and costed by CASCADE. Pick a message to inspect its route on the right.
              </p>
            </motion.div>
          )}
          <AnimatePresence initial={false}>
            {turns.map((t) => (
              <motion.div key={t.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-2">
                <div className="flex justify-end">
                  <div className="max-w-[80%] rounded-[var(--radius-card)] bg-[var(--color-surface-2)] px-4 py-2.5 text-[14px]">{t.user}</div>
                </div>
                <button
                  onClick={() => setSelected(t.id)}
                  className={`block w-full max-w-[85%] rounded-[var(--radius-card)] border px-4 py-3 text-left transition ${
                    current?.id === t.id ? 'border-[var(--color-gold-deep)] glow' : 'border-[var(--color-line)]'
                  } bg-[var(--color-surface-1)]`}
                >
                  {t.result ? (
                    <>
                      <div className="whitespace-pre-wrap text-[14px] leading-relaxed">{t.result.text}</div>
                      <div className="mt-2.5 flex flex-wrap items-center gap-2">
                        <CertBadge ext={t.result.cascade} />
                        <TierChip tier={t.result.cascade.tier} executor={t.result.cascade.executor_id} />
                        {lengthOf(t.events) && (
                          <span
                            className="num rounded-full border border-[var(--color-line)] px-2 py-0.5 text-[11px] text-[var(--color-dim)]"
                            title="Certified answer-length class (N4)"
                          >
                            {lengthOf(t.events)}
                          </span>
                        )}
                        <CostChip usd={t.result.cascade.cost_usd} tokensIn={t.result.usage.prompt_tokens} tokensOut={t.result.usage.completion_tokens} />
                      </div>
                    </>
                  ) : t.error ? (
                    <div className="text-[13px] text-[var(--color-bad)]">{t.error}</div>
                  ) : (
                    <div className="flex items-center gap-2 text-[13px] text-[var(--color-dim)]">
                      <motion.span
                        className="h-2 w-2 rounded-full bg-[var(--color-gold)]"
                        animate={{ opacity: [0.3, 1, 0.3] }}
                        transition={{ repeat: Infinity, duration: 1 }}
                      />
                      Routing, executing, verifying…
                    </div>
                  )}
                </button>
              </motion.div>
            ))}
          </AnimatePresence>
          <div ref={endRef} />
        </div>

        <form
          className="border-t border-[var(--color-line)] bg-[var(--color-surface-1)] p-3 sm:p-4"
          onSubmit={(e) => {
            e.preventDefault()
            void send()
          }}
        >
          <div className="flex items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  void send()
                }
              }}
              rows={1}
              placeholder="Message CASCADE…"
              aria-label="Message"
              className="min-h-[44px] flex-1 resize-none rounded-[10px] border border-[var(--color-line)] bg-[var(--color-surface-2)] px-3.5 py-2.5 text-[14px] outline-none placeholder:text-[#5a5a63] focus:border-[var(--color-gold-deep)]"
            />
            <motion.button
              whileTap={{ scale: 0.96 }}
              disabled={busy || !input.trim()}
              className="h-[44px] rounded-[10px] bg-[var(--color-gold)] px-5 text-[14px] font-semibold text-[var(--color-bg)] disabled:opacity-40"
            >
              Send
            </motion.button>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-4 text-[12px] text-[var(--color-dim)]">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={detailed} onChange={(e) => setDetailed(e.target.checked)} className="accent-[var(--color-gold)]" />
              Detailed
            </label>
            <label className="flex items-center gap-1.5">
              Profile
              <select
                value={profile}
                onChange={(e) => setProfile(e.target.value)}
                className="rounded-md border border-[var(--color-line)] bg-[var(--color-surface-2)] px-1.5 py-0.5 text-[var(--color-text)]"
              >
                {profiles.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
          </div>
        </form>
      </main>

      {/* Route inspector */}
      <aside className="hidden min-h-0 flex-col gap-5 overflow-y-auto border-l border-[var(--color-line)] bg-[var(--color-surface-1)] p-5 md:flex" aria-label="Route inspector">
        <h2 className="text-[12px] font-semibold uppercase tracking-[0.18em] text-[var(--color-dim)]">Route inspector</h2>
        <ScoreDial
          score={estimateOf(current?.events)?.score ?? null}
          uncertainty={estimateOf(current?.events)?.u}
          task={estimateOf(current?.events)?.task}
        />
        {current?.events.some((e) => e.type === 'failsafe') && (
          <div className="rounded-[10px] border border-[var(--color-bad)] px-3 py-2 text-[12px] text-[var(--color-bad)]">
            Cell revoked: routed up to a certified tier (fail-safe).
          </div>
        )}
        <VerifyTrail events={current?.events ?? []} />
        <RouteRail events={current?.events ?? []} running={!!current && !current.result && !current.error} />
        {current?.result && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="rounded-[var(--radius-card)] border border-[var(--color-line)] p-3.5">
            <div className="mb-2 text-[12px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">Net cost</div>
            {Object.entries(current.result.cascade.cost_terms).map(([k, v]) => (
              <div key={k} className="flex justify-between text-[13px]">
                <span className="text-[var(--color-dim)]">{k}</span>
                <span className="num">${v.toFixed(6)}</span>
              </div>
            ))}
            <div className="mt-2 flex justify-between border-t border-[var(--color-line)] pt-2 text-[13px] font-semibold">
              <span>total</span>
              <span className="num text-[var(--color-gold-bright)]">${current.result.cascade.cost_usd.toFixed(6)}</span>
            </div>
          </motion.div>
        )}
      </aside>
      </>
      )}
    </div>
  )
}

// Small screens: logo + horizontally scrollable screen tabs (the sidebar is desktop-only).
function MobileNav({ view, setView }: { view: View; setView: (v: View) => void }) {
  return (
    <header className="border-b border-[var(--color-line)] px-4 py-2.5 lg:hidden">
      <Logo />
      <nav aria-label="Screens" className="mt-2 flex gap-1 overflow-x-auto">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            onClick={() => setView(v.id)}
            aria-current={view === v.id ? 'page' : undefined}
            className={`shrink-0 rounded-full px-3 py-1 text-[12px] ${view === v.id ? 'bg-[var(--color-surface-2)] text-[var(--color-gold)]' : 'text-[var(--color-dim)]'}`}
          >
            {v.label}
          </button>
        ))}
      </nav>
    </header>
  )
}
