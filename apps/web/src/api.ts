import { errorMessage } from './errors'

// Miroir TypeScript de `Decision` (packages/contracts/src/marketgpt_contracts/models.py).
// Si le contrat Python change, mettre ce type à jour dans la même PR.
export type Action = 'buy' | 'sell' | 'hold'

export interface Decision {
  ticker: string
  as_of: string // YYYY-MM-DD
  horizon_days: number
  action: Action
  confidence?: number | null // 0..1, absente quand le modèle n'en donne pas (Qwen fine-tuné)
  justification: string
  key_factors: string[]
  model?: string | null // modèle qui a répondu ; absent = Qwen original
  notes?: string[] // remarques du système, pas du modèle
  displaySource?: string // legacy UI metadata, kept for saved conversations
  disclaimer: string
}

// Modèles proposés dans le chat (GET /api/chat/models).
export type ChatModelId = 'original' | 'specialized'

export interface ChatModel {
  id: ChatModelId
  label: string
  available: boolean
  reason?: string | null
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

async function send(path: string, question: string, model?: ChatModelId): Promise<Response> {
  let res: Response
  try {
    res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(model ? { question, model } : { question }),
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
export async function chat(question: string, model?: ChatModelId): Promise<ChatReply> {
  return (await send('/api/chat', question, model)).json()
}

/** Modèles du chat et leur disponibilité ; liste vide si l'API ne répond pas. */
export async function chatModels(): Promise<ChatModel[]> {
  try {
    const res = await fetch('/api/chat/models')
    return res.ok ? ((await res.json()) as ChatModel[]) : []
  } catch {
    return []
  }
}

/**
 * Comme chat(), en suivant l'avancement : `onStep` est appelé à chaque étape réelle du pipeline.
 * Une question hors sujet n'annonce aucune étape, seulement la réponse.
 */
export async function chatStream(
  question: string,
  onStep: (step: ChatStep) => void,
  model?: ChatModelId,
): Promise<ChatReply> {
  const res = await send('/api/chat/stream', question, model)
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
