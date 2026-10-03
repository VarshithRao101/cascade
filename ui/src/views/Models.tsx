import { useEffect, useState } from 'react'
import { modelsConfig, saveModels, storeKey, type ModelsConfig, type ModelsDoc, type SubModel } from '../lib/api'
import { Card, ErrorBox, Loading, Page } from './common'

const TIERS = ['T0', 'T1', 'T2', 'T3']

// Models & Tiers screen (docs/09 §6): edit models.yaml through a validated form, see key
// status (never the key), and the latest fingerprint per model (N5).
export function Models() {
  const [cfg, setCfg] = useState<ModelsConfig | null>(null)
  const [doc, setDoc] = useState<ModelsDoc | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = () =>
    modelsConfig()
      .then((c) => {
        setCfg(c)
        setDoc(structuredClone(c.models))
      })
      .catch((e) => setErr(String(e)))
  useEffect(() => {
    load()
  }, [])

  function edit(tier: string, i: number, patch: Partial<SubModel>) {
    setDoc((d) => {
      if (!d) return d
      const n = structuredClone(d)
      n.tiers[tier].submodels[i] = { ...n.tiers[tier].submodels[i], ...patch }
      return n
    })
  }
  function addModel(tier: string) {
    setDoc((d) => {
      if (!d) return d
      const n = structuredClone(d)
      const provider = Object.keys(n.providers)[0]
      n.tiers[tier] = n.tiers[tier] ?? { submodels: [] }
      n.tiers[tier].submodels.push({ id: `${tier.toLowerCase()}x`, provider, model: '', ctx: 8192, family: 'unknown' })
      return n
    })
  }
  function remove(tier: string, i: number) {
    setDoc((d) => {
      if (!d) return d
      const n = structuredClone(d)
      n.tiers[tier].submodels.splice(i, 1)
      if (n.tiers[tier].submodels.length === 0) delete n.tiers[tier]
      return n
    })
  }
  async function save() {
    if (!doc) return
    setSaving(true)
    setErr(null)
    setMsg(null)
    try {
      const r = await saveModels(doc)
      setMsg(r.restart_required ? 'Saved. Restart the server to apply; changed models will be detected and their cells revoked (N5).' : 'Saved.')
    } catch (e) {
      setErr(String(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Page
      title="Models & Tiers"
      subtitle="Tiers are ordered cheap → strong; decimals of the score pick the sub-tier model. Every model needs a price in prices.yaml. Keys are stored in the OS keyring and never shown again."
      actions={
        cfg?.editable && (
          <button
            onClick={save}
            disabled={saving}
            className="rounded-[8px] bg-[var(--color-gold)] px-4 py-1.5 text-[13px] font-semibold text-[var(--color-bg)] disabled:opacity-60"
          >
            {saving ? 'Saving…' : 'Validate & save'}
          </button>
        )
      }
    >
      {err && <ErrorBox error={err} />}
      {msg && <div className="mb-4 rounded-[10px] border border-[var(--color-ok)] px-3 py-2 text-[13px] text-[var(--color-ok)]">{msg}</div>}
      {!cfg && !err && <Loading what="models" />}
      {cfg && doc && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-4">
            {!cfg.editable && (
              <div className="rounded-[10px] border border-[var(--color-warn)] px-3 py-2 text-[12px] text-[var(--color-warn)]">
                Read-only: the server runs on the bundled templates. Run <code className="num">cascade init</code> for an editable config.
              </div>
            )}
            {TIERS.filter((t) => doc.tiers[t] || cfg.editable).map((tier) => (
              <Card key={tier} title={tier}>
                <div className="space-y-2">
                  {(doc.tiers[tier]?.submodels ?? []).map((sm, i) => {
                    const fp = cfg.fingerprints[sm.id]
                    const price = cfg.prices[sm.id]
                    return (
                      <div key={i} className="grid grid-cols-2 gap-2 rounded-[10px] border border-[var(--color-line)] p-2.5 md:grid-cols-[110px_120px_minmax(0,1fr)_90px_auto]">
                        <Field label="id" value={sm.id} disabled={!cfg.editable} onChange={(v) => edit(tier, i, { id: v })} />
                        <label className="text-[11px] text-[var(--color-dim)]">
                          provider
                          <select
                            disabled={!cfg.editable}
                            value={sm.provider}
                            onChange={(e) => edit(tier, i, { provider: e.target.value })}
                            className="mt-0.5 block w-full rounded-[6px] border border-[var(--color-line)] bg-[var(--color-surface-2)] px-2 py-1 text-[12px] text-[var(--color-text)]"
                          >
                            {Object.keys(doc.providers).map((p) => (
                              <option key={p}>{p}</option>
                            ))}
                          </select>
                        </label>
                        <Field label="model" value={sm.model} disabled={!cfg.editable} onChange={(v) => edit(tier, i, { model: v })} />
                        <Field label="context" value={String(sm.ctx)} disabled={!cfg.editable} onChange={(v) => edit(tier, i, { ctx: Number(v) || 0 })} />
                        <div className="flex items-end justify-end">
                          {cfg.editable && (
                            <button onClick={() => remove(tier, i)} className="text-[12px] text-[var(--color-bad)]" aria-label={`remove ${sm.id}`}>
                              remove
                            </button>
                          )}
                        </div>
                        <div className="col-span-full flex flex-wrap gap-x-4 text-[11px] text-[var(--color-dim)]">
                          <span>family {sm.family}</span>
                          <span className="num">{price ? `$${price.input_per_mtok}/$${price.output_per_mtok} per 1M` : 'no price yet: add it to prices.yaml'}</span>
                          <span className="num" title={fp?.fp}>
                            {fp ? `fingerprint ${fp.method} · ${new Date(fp.ts).toLocaleDateString()}` : 'not fingerprinted yet'}
                          </span>
                        </div>
                      </div>
                    )
                  })}
                  {cfg.editable && (
                    <button onClick={() => addModel(tier)} className="text-[12px] text-[var(--color-gold)]">
                      + add model to {tier}
                    </button>
                  )}
                </div>
              </Card>
            ))}
          </div>
          <div className="space-y-4">
            <Card title="Providers & keys">
              <ul className="space-y-3">
                {Object.entries(doc.providers).map(([name, p]) => (
                  <li key={name} className="text-[12px]">
                    <div className="flex justify-between">
                      <span className="font-semibold">{name}</span>
                      <span className="text-[var(--color-dim)]">{p.kind}</span>
                    </div>
                    {p.base_url && <div className="num truncate text-[var(--color-dim)]">{p.base_url}</div>}
                    {p.api_key_env && <KeyRow name={p.api_key_env} status={cfg.keys[p.api_key_env]} onStored={load} />}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </Page>
  )
}

function Field({ label, value, onChange, disabled }: { label: string; value: string; onChange: (v: string) => void; disabled?: boolean }) {
  return (
    <label className="text-[11px] text-[var(--color-dim)]">
      {label}
      <input
        disabled={disabled}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="num mt-0.5 block w-full rounded-[6px] border border-[var(--color-line)] bg-[var(--color-surface-2)] px-2 py-1 text-[12px] text-[var(--color-text)]"
      />
    </label>
  )
}

// Masked, write-only key entry: the value goes to the backend once and is cleared locally.
export function KeyRow({ name, status, onStored }: { name: string; status?: string; onStored?: () => void }) {
  const [val, setVal] = useState('')
  const [state, setState] = useState<string | null>(null)
  async function submit() {
    if (!val) return
    try {
      const r = await storeKey(name, val)
      setState(`stored in ${r.stored}`)
      setVal('')
      onStored?.()
    } catch (e) {
      setState(String(e))
    }
  }
  const ok = status === 'env' || status === 'keyring'
  return (
    <div className="mt-1.5">
      <div className="flex justify-between text-[11px]">
        <span className="num">{name}</span>
        <span style={{ color: ok ? 'var(--color-ok)' : 'var(--color-warn)' }}>{ok ? `set (${status})` : 'missing'}</span>
      </div>
      <div className="mt-1 flex gap-1.5">
        <input
          type="password"
          autoComplete="off"
          value={val}
          onChange={(e) => setVal(e.target.value)}
          placeholder={ok ? 'replace key…' : 'paste API key…'}
          aria-label={`API key for ${name}`}
          className="min-w-0 flex-1 rounded-[6px] border border-[var(--color-line)] bg-[var(--color-surface-2)] px-2 py-1 text-[12px]"
        />
        <button onClick={submit} className="rounded-[6px] border border-[var(--color-gold-deep)] px-2 text-[12px] text-[var(--color-gold)]">
          Save
        </button>
      </div>
      {state && <div className="mt-1 text-[11px] text-[var(--color-dim)]">{state}</div>}
    </div>
  )
}
