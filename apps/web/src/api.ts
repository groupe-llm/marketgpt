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

export const ACTION_LABELS: Record<Action, string> = {
  buy: 'Acheter',
  sell: 'Vendre',
  hold: 'Conserver',
}

export async function ask(question: string): Promise<Decision> {
  let res: Response
  try {
    res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
  } catch {
    throw new Error("API injoignable. Lance « npm run dev:app -w apps/web » à la racine du repo.")
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    if (body.detail) throw new Error(body.detail)
    // Sans "detail", c'est le proxy Vite qui répond : le backend ne tourne pas.
    throw new Error(
      res.status >= 500
        ? "API injoignable. Lance « npm run dev:app -w apps/web » à la racine du repo."
        : `Erreur HTTP ${res.status}`,
    )
  }
  return res.json()
}
