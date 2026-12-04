// Miroir TypeScript de `Decision` (packages/contracts/src/marketgpt_contracts/models.py).
// Si le contrat Python change, mettre ce type à jour dans la même PR.
export type Action = 'buy' | 'sell' | 'hold'

export interface Decision {
  ticker: string
  as_of: string // YYYY-MM-DD
  horizon_days: number
  action: Action
  confidence: number // 0..1
  justification: string
  key_factors: string[]
  disclaimer: string
}

export async function ask(question: string): Promise<Decision> {
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `Erreur HTTP ${res.status}`)
  }
  return res.json()
}
