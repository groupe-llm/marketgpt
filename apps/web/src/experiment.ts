export const strategies = [
  'original',
  'specialized',
  'teacher',
  'passive',
] as const
export type Strategy = (typeof strategies)[number]
export const variants = ['original', 'specialized'] as const
export const names = {
  original: 'Original Qwen',
  specialized: 'Fine-tuned Qwen',
  teacher: 'Rule-based teacher',
  passive: 'Passive SPY',
}
export const colors = {
  original: '#5285DF',
  specialized: '#16A085',
  teacher: '#D39A38',
  passive: '#9299A5',
}
export type Metrics = Record<string, number | null>
interface Prediction {
  raw: string
  seconds: number
  cached: boolean
  checks: Record<string, unknown>
}
interface StrategyRow {
  before: { cash: number; shares: number }
  allocation: {
    action: string
    target: number
    justification: string
    evidence?: string[]
    risks?: string[]
    confidence?: number
  }
  previous_exposure: number
  equity: number
  pnl: number
  exposure: number
  fill: {
    quantity: number
    price: number
    fee: number
    slippage: number
  } | null
  inference: Prediction | null
}
export interface Session {
  human?: Record<string, unknown>
  day: string
  next_session: string
  cutoff: string
  history: { session: string; close: number }[]
  signals: Record<string, unknown>
  sources: unknown[]
  fixed_input: unknown
  reference: unknown
  fixed: Record<(typeof variants)[number], Prediction>
  strategies: Record<Strategy, StrategyRow>
  open: number
  close: number
  observed: string
}
export interface Design {
  profile:string
  output_tokens: number
  name: string
  sessions: number
  initial: number
  fee_bps: number
  slip_bps: number
  scenario: string
  allow_reconstructed: boolean
  start: string | null
  end: string | null
}
export interface Manifest {
  design: Design
  asset: string
  dates: string[]
  eligible: number
  max_calls: number
  dataset: string
  dataset_version: string
  teacher: string
  source: string
  code: string
  models: unknown
  training: Record<string, unknown> | null
  limitations: string[]
}
export interface Summary {
  detail?:string;checkpoints?:number;first?:string;last?:string;dataset?:string
  id: string
  name: string
  status: string
  created: string
}
export interface Report {
  human?: Record<string, unknown>
  id: string
  manifest: Manifest
  status: string
  days: Session[]
  metrics: Record<Strategy, Metrics>
  intelligence: Record<(typeof variants)[number], Metrics>
  detail: string
  logs: { at: string; message: string }[]
  performance: {
    elapsed_seconds: number
    checkpoint_seconds: number | null
    eta_seconds: number | null
    failures: number
    calls: number
    hits: number
    seconds: number
    tokens_in: number
    tokens_out: number
    gpu_bytes: number
  }
  created: string
}
export const number = (v: number | null | undefined, digits = 2) =>
  v == null
    ? '—'
    : v.toLocaleString('en-US', {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      })
export const percent = (v: number | null | undefined) =>
  v == null ? '—' : number(v * 100) + '%'
export const money = (v: number | null | undefined) =>
  v == null ? '—' : '$' + number(v)
export const pretty = (obj: unknown) => JSON.stringify(obj, null, 2)
