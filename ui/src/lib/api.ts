// Thin client for the CASCADE server (docs/09 §8, docs/10 §2).

export type Role = 'user' | 'assistant' | 'system'
export interface ChatMsg {
  role: Role
  content: string
}

export interface Certificate {
  cell_id: string
  state: 'CERTIFIED' | 'PROVISIONAL' | 'REVOKED' | 'UNCERTIFIED'
  epsilon: number
  delta: number
  epoch: number
}

export interface CascadeExt {
  assurance: 'certified' | 'fallback' | 'low' | 'abstain'
  certificate: Certificate
  tier: string
  executor_id: string
  escalations: number
  cost_usd: number
  cost_terms: Record<string, number>
  trace_id: string
}

export interface ChatResult {
  text: string
  usage: { prompt_tokens: number; completion_tokens: number }
  cascade: CascadeExt
}

export interface TraceEvent {
  type: string
  ts: string
  query_id: string
  stage: string | null
  data: Record<string, unknown>
}

export interface Health {
  status: string
  version: string
  run_id: string | null
  executors: Record<string, string>
  executor_kinds?: Record<string, string>
}

function headers(): HeadersInit {
  const token = localStorageSafe('cascade.localToken')
  return token
    ? { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }
    : { 'Content-Type': 'application/json' }
}

export function localStorageSafe(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

async function json<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${await r.text()}`)
  return (await r.json()) as T
}

export async function chat(messages: ChatMsg[], model: string, detailed: boolean, sessionId?: string): Promise<ChatResult> {
  const r = await fetch('/v1/chat/completions', {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ model, messages, cascade: { detailed, session_id: sessionId } }),
  })
  const body = await json<{
    choices: { message: { content: string } }[]
    usage: ChatResult['usage']
    cascade: CascadeExt
  }>(r)
  return { text: body.choices[0].message.content, usage: body.usage, cascade: body.cascade }
}

export async function trace(id: string): Promise<TraceEvent[]> {
  const r = await fetch(`/cascade/v1/trace/${encodeURIComponent(id)}`, { headers: headers() })
  return (await json<{ events: TraceEvent[] }>(r)).events
}

export async function health(): Promise<Health> {
  return json<Health>(await fetch('/cascade/v1/health'))
}

export async function models(): Promise<string[]> {
  const r = await fetch('/v1/models', { headers: headers() })
  return (await json<{ data: { id: string }[] }>(r)).data.map((m) => m.id)
}

// ---- P7 screens: certificates, events, ledger, models & tiers, keys, settings ----
export interface Cell {
  key: { task_type: string; executor_id: string; verifier_id: string; band: string }
  state: Certificate['state']
  epsilon: number
  delta: number
  n: number
  k: number
  p_value: number | null
  epoch: number
  deps: Record<string, string>
  revoke_reason: string | null
}

export interface EventsResult {
  changes: { ts: string; kind: string; component: string; cells_revoked: number; detail: Record<string, unknown> }[]
  history: { ts: string; cell_id: string; epoch: number; from: string | null; to: string; reason: string }[]
}

export interface LedgerOverview {
  runs: number
  queries: number
  total_usd?: number
  usd_per_1k?: number
  by_term_per_1k?: Record<string, number>
  tokens_in?: number
  tokens_out?: number
  latency_p50_ms?: number
  latency_p95_ms?: number
  escalation_rate?: number
  verified_rate?: number
  failsafe_rate?: number
  audit_rate?: number
  executor_share?: Record<string, number>
  energy?: string
  offline_usd: Record<string, number>
}

export interface SubModel {
  id: string
  provider: string
  model: string
  ctx: number
  family: string
  mock?: Record<string, number> | null
}
export interface ModelsDoc {
  providers: Record<string, { kind: string; base_url: string | null; api_key_env: string | null }>
  tiers: Record<string, { submodels: SubModel[] }>
}
export interface ModelsConfig {
  models: ModelsDoc
  keys: Record<string, 'env' | 'keyring' | 'missing'>
  fingerprints: Record<string, { ts: string; fp: string; method: string } | null>
  editable: boolean
  prices: Record<string, { input_per_mtok: number; output_per_mtok: number }>
}

export interface Settings {
  policy: Record<string, unknown>
  flags: Record<string, boolean>
  paths: Record<string, string | null>
  mcp: { command: string; claude_code: string; json: unknown }
  log_content: boolean
}

export async function cells(): Promise<Cell[]> {
  return (await json<{ cells: Cell[] }>(await fetch('/cascade/v1/certificates', { headers: headers() }))).cells
}
export async function events(): Promise<EventsResult> {
  return json<EventsResult>(await fetch('/cascade/v1/events', { headers: headers() }))
}
export async function ledgerOverview(): Promise<LedgerOverview> {
  return json<LedgerOverview>(await fetch('/cascade/v1/ledger/overview', { headers: headers() }))
}
export async function modelsConfig(): Promise<ModelsConfig> {
  return json<ModelsConfig>(await fetch('/cascade/v1/config/models', { headers: headers() }))
}
export async function saveModels(doc: ModelsDoc): Promise<{ saved: boolean; restart_required: boolean }> {
  return json(await fetch('/cascade/v1/config/models', { method: 'PUT', headers: headers(), body: JSON.stringify(doc) }))
}
export async function storeKey(name: string, value: string): Promise<{ stored: string; name: string }> {
  return json(await fetch('/cascade/v1/keys', { method: 'POST', headers: headers(), body: JSON.stringify({ name, value }) }))
}
export async function settings(): Promise<Settings> {
  return json<Settings>(await fetch('/cascade/v1/settings', { headers: headers() }))
}
