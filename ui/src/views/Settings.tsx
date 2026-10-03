import { useEffect, useState } from 'react'
import { settings as fetchSettings, type Settings as SettingsT } from '../lib/api'
import { Card, ErrorBox, Loading, Page } from './common'

// Settings (docs/09 §6): policy, ablation flags (read-only here; edit policy.yaml), MCP
// connection snippets with copy buttons, data locations.
export function Settings() {
  const [s, setS] = useState<SettingsT | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    fetchSettings().then(setS).catch((e) => setErr(String(e)))
  }, [])
  return (
    <Page title="Settings" subtitle="Connect CASCADE to Claude Code, Antigravity or any MCP client; review the risk policy and the ablation flags.">
      {err && <ErrorBox error={err} />}
      {!s && !err && <Loading what="settings" />}
      {s && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="MCP connection" className="lg:col-span-2">
            <p className="mb-2 text-[12px] text-[var(--color-dim)]">Claude Code (run in a terminal):</p>
            <Copyable text={s.mcp.claude_code} />
            <p className="mb-2 mt-4 text-[12px] text-[var(--color-dim)]">Antigravity and other MCP clients (JSON config entry):</p>
            <Copyable text={JSON.stringify(s.mcp.json, null, 2)} />
          </Card>
          <Card title="Risk policy">
            <dl className="grid grid-cols-[150px_1fr] gap-y-1 text-[12px]">
              {Object.entries(s.policy)
                .filter(([, v]) => typeof v !== 'object' || v === null)
                .map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-[var(--color-dim)]">{k}</dt>
                    <dd className="num">{String(v)}</dd>
                  </div>
                ))}
            </dl>
            <h3 className="mb-1 mt-3 text-[11px] uppercase tracking-[0.14em] text-[var(--color-dim)]">profiles</h3>
            <ul className="space-y-0.5 text-[12px]">
              {Object.entries((s.policy.profiles ?? {}) as Record<string, { epsilon: number; delta: number; setup: string }>).map(([k, p]) => (
                <li key={k} className="num">
                  {k}: ε {p.epsilon} · δ {p.delta} · setup {p.setup}
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Ablation flags">
            <ul className="grid grid-cols-2 gap-1 text-[12px]">
              {Object.entries(s.flags).map(([k, v]) => (
                <li key={k} className="flex items-center gap-1.5">
                  <span aria-hidden style={{ color: v ? 'var(--color-ok)' : 'var(--color-bad)' }}>
                    {v ? '●' : '○'}
                  </span>
                  <span className="num">{k}</span>
                  <span className="sr-only">{v ? 'on' : 'off'}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] text-[var(--color-dim)]">Edit flags in policy.yaml; every novelty component must show a measured gain or it is cut.</p>
          </Card>
          <Card title="Data locations" className="lg:col-span-2">
            <ul className="space-y-1 text-[12px]">
              {Object.entries(s.paths).map(([k, v]) => (
                <li key={k} className="flex justify-between gap-3">
                  <span className="text-[var(--color-dim)]">{k}</span>
                  <span className="num truncate">{v ?? 'bundled templates (read-only)'}</span>
                </li>
              ))}
              <li className="flex justify-between gap-3">
                <span className="text-[var(--color-dim)]">store prompts/answers locally</span>
                <span>{s.log_content ? 'yes' : 'no'}</span>
              </li>
            </ul>
          </Card>
        </div>
      )}
    </Page>
  )
}

function Copyable({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <div className="relative">
      <pre className="num overflow-x-auto rounded-[8px] border border-[var(--color-line)] bg-[var(--color-bg)] p-3 pr-16 text-[12px]">{text}</pre>
      <button
        onClick={() => {
          navigator.clipboard
            ?.writeText(text)
            .then(() => {
              setDone(true)
              setTimeout(() => setDone(false), 1500)
            })
            .catch(() => undefined)
        }}
        className="absolute right-2 top-2 rounded-[6px] border border-[var(--color-gold-deep)] px-2 py-0.5 text-[11px] text-[var(--color-gold)]"
      >
        {done ? 'copied' : 'copy'}
      </button>
    </div>
  )
}
