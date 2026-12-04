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
  displaySource?: string // UI metadata from response headers, optional for saved conversations
  disclaimer: string
}

// Miroir de `DecisionReply | MessageReply` (= `ChatReply` côté Python) : réponse de /api/chat.
export type ChatReply =
  | { kind: 'decision'; decision: Decision }
  | { kind: 'message'; text: string }

export const ACTION_LABELS: Record<Action, string> = {
  buy: 'Acheter',
  sell: 'Vendre',
  hold: 'Conserver',
}

async function post<T>(path: string, question: string): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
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
  const result = await res.json()
  if (result.kind === 'decision' && res.headers.has('X-MarketGPT-Data')) {
    const data = {
      fixture: 'Données synthétiques',
      prices: 'Cours réels · actualités synthétiques',
    }[res.headers.get('X-MarketGPT-Data') ?? ''] ?? 'Données fournisseur'
    const inference = res.headers.get('X-MarketGPT-Inference') === 'fake' ? 'règles de démonstration' : 'inférence LLM'
    result.decision.displaySource = data + ' · ' + inference
  }
  return result
}

/** Toujours une décision (route d'origine). */
export function ask(question: string): Promise<Decision> {
  return post<Decision>('/api/ask', question)
}

/** Une décision, ou un message quand la question n'appelle pas de décision. */
export function chat(question: string): Promise<ChatReply> {
  return post<ChatReply>('/api/chat', question)
}
