import { errorMessage } from './errors'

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
  displaySource?: string // legacy UI metadata, kept for saved conversations
  disclaimer: string
}

// Miroir de `DecisionReply | MessageReply` (= `ChatReply` côté Python) : réponse de /api/chat.
export type ChatReply = { kind: 'decision'; decision: Decision } | { kind: 'message'; text: string }

// Étapes d'une décision, annoncées par /api/chat/stream au moment où elles commencent.
export type ChatStep = 'market' | 'news' | 'model'

type StreamEvent =
  | { type: 'step'; step: ChatStep }
  | { type: 'reply'; reply: ChatReply }
  | { type: 'error'; status: number; detail: string }

export const ACTION_LABELS: Record<Action, string> = {
  buy: 'Acheter',
  sell: 'Vendre',
  hold: 'Conserver',
}

const UNREACHABLE = 'API injoignable. Lance « npm run dev:app -w apps/web » à la racine du repo.'

async function send(path: string, question: string): Promise<Response> {
  let res: Response
  try {
    res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
  } catch {
    throw new Error(UNREACHABLE)
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = errorMessage(body.detail)
    if (detail) throw new Error(detail)
    // Sans "detail", c'est le proxy Vite qui répond : le backend ne tourne pas.
    throw new Error(res.status >= 500 ? UNREACHABLE : `Erreur HTTP ${res.status}`)
  }
  return res
}

async function post<T>(path: string, question: string): Promise<T> {
  return (await send(path, question)).json()
}

/** Toujours une décision (route d'origine). */
export function ask(question: string): Promise<Decision> {
  return post<Decision>('/api/ask', question)
}

/** Une décision, ou un message quand la question n'appelle pas de décision. */
export function chat(question: string): Promise<ChatReply> {
  return post<ChatReply>('/api/chat', question)
}

/**
 * Comme chat(), en suivant l'avancement : `onStep` est appelé à chaque étape réelle du pipeline.
 * Une question hors sujet n'annonce aucune étape, seulement la réponse.
 */
export async function chatStream(
  question: string,
  onStep: (step: ChatStep) => void,
): Promise<ChatReply> {
  const res = await send('/api/chat/stream', question)
  if (!res.body) throw new Error(UNREACHABLE)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let end: number
    while ((end = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, end).trim()
      buffer = buffer.slice(end + 1)
      if (!line) continue
      const event = JSON.parse(line) as StreamEvent
      if (event.type === 'step') onStep(event.step)
      else if (event.type === 'reply') return event.reply
      else throw new Error(event.detail)
    }
  }
  throw new Error('Réponse interrompue avant la fin : relance la question.')
}
