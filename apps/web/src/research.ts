import { errorMessage } from './errors'

export interface Config {
  kind: 'archive'
  variant?: 'original' | 'specialized' | null
  mode: 'historical' | 'forward'
  start: string
  end: string
  initial: number
  fee_bps: number
  slip_bps: number
  min_trade?: number
}
export interface Snapshot {
  instrument: string
  cutoff: string
  kind: string
  source: string
  version?: string
  history: { session: string; close: number }[]
  news: {
    headline: string
    source: string
    published_at: string
    url?: string
    summary: string
    sentiment?: number
    relevance?: number
  }[]
  predictions: {
    family: string
    version: string
    horizon: string
    predicted_close_usd: number
  }[]
  indicators?: Record<string, number>
  issues?: string[]
}
export interface RunInfo {
  id: string
  status: string
  config: Config
}
interface Account {
  cash: number
  shares: number
  basis: number
  realized: number
}
interface Entry {
  decision: {
    snapshot: Snapshot & { portfolio: Account; exposure: number }
    snapshot_id: string
    latency_s: number
    allocation: {
      action: string
      target: number
      direction: string
      justification: string
      evidence: string[]
      risks: string[]
      confidence?: number
    }
  }
  outcome?: {
    session: string
    open: number
    close: number
    equity: number
    benchmark: number
    exposure: number
    unrealized: number
    account: Account
    direction: string
    fill: { price: number; fee: number; quantity: number } | null
  }
}
export interface Run extends RunInfo {
  failures?: { recorded: string; message: string }[]
  fallbacks?: number
  worker_alive?: boolean
  error?: string
  manifest: {
    engine: { model?: string; variant?: string; base?: string }
    source: string
    provenance: string
  }
  total: number
  metrics: {
    initial: number
    final: number
    total_return: number
    benchmark_return: number
    excess: number
    max_drawdown: number
    sharpe: number | null
    sessions: number
    drawdowns: number[]
    fees: number
    slippage: number
    dividends?: number
    accuracy: number | null
  }
  journal: Record<string, Entry>
}
export const usd = (n: number) => n.toLocaleString('fr-FR', { style: 'currency', currency: 'USD' })
export const pct = (n: number) =>
  n.toLocaleString('fr-FR', { style: 'percent', maximumFractionDigits: 2 })
export async function research<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api/research/' + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw Error(errorMessage(error.detail) ?? 'Requête refusée (' + response.status + ')')
  }
  return response.json()
}
