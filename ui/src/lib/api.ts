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
  assurance: 'certified' | 'low' | 'abstain'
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
