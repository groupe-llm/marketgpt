// Types des cohortes Trading Lab, générés depuis l'API (npm run gen:api), et formats d'affichage.
import type { components } from './generated/api'

type Schemas = components['schemas']

export const strategies = ['original', 'specialized', 'teacher', 'passive'] as const
export type Strategy = (typeof strategies)[number]
export const variants = ['original', 'specialized'] as const
export type Variant = (typeof variants)[number]
export const names: Record<Strategy, string> = {
  original: 'Qwen original',
  specialized: 'Qwen spécialisé',
  teacher: 'Professeur à règles',
  passive: 'SPY passif',
}
export const colors: Record<Strategy, string> = {
  original: '#5285DF',
  specialized: '#16A085',
  teacher: '#D39A38',
  passive: '#9299A5',
}
export const actions: Record<string, string> = {
  buy: 'Acheter',
  sell: 'Vendre',
  hold: 'Conserver',
}
export const statuses: Record<string, string> = {
  queued: 'En file',
  running: 'En cours',
  paused: 'En pause',
  failed: 'Échec',
  cancelled: 'Annulée',
  completed: 'Terminée',
}
export const scenarios: Record<string, string> = {
  continuous: 'Période continue',
  bullish: 'Marché haussier',
  bearish: 'Marché baissier',
  sideways: 'Marché sans tendance',
  volatile: 'Marché volatil',
}

/** Mesures scalaires affichées (les séries `returns` et `drawdowns` ne sont pas lues ici). */
export type Metrics = Record<string, number | null>
type Scored = {
  metrics: Record<Strategy, Metrics>
  intelligence: Record<Variant, Metrics>
}

export type Session = Schemas['Session']
export type Summary = Schemas['ExperimentSummary']
export type Manifest = Schemas['Manifest']
export type Design = Schemas['Design']
/** Cohorte sans son journal, interrogée pendant l'exécution. */
export type Overview = Schemas['Overview'] & Scored
/** Cohorte complète : vue d'ensemble et séances chargées. */
export type Report = Schemas['Report'] & Scored
export type Plan = Schemas['Plan'] & { manifest: Manifest }

export const number = (v: number | null | undefined, digits = 2) =>
  v == null
    ? '—'
    : v.toLocaleString('fr-FR', {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      })
export const percent = (v: number | null | undefined) => (v == null ? '—' : number(v * 100) + ' %')
export const money = (v: number | null | undefined) => (v == null ? '—' : number(v) + ' $')
export const pretty = (obj: unknown) => JSON.stringify(obj, null, 2)

/** Code de la cohorte : identité des sources (v2) ou commit seul (v1). */
export function codeLabel(code: Manifest['code']): string {
  if (typeof code === 'string') return code
  const c = code as { commit?: string; dirty?: boolean | null; source_sha?: string }
  return `${c.commit ?? 'unknown'}${c.dirty ? ' (modifications locales)' : ''} · sources ${
    c.source_sha?.slice(0, 12) ?? '—'
  }`
}
