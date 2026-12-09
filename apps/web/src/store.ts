// État global de l'interface : conversations (persistées dans le navigateur) et sélection.
import { computed, reactive, watch } from 'vue'
import type { Action, ChatModelId, ChatStep, Decision } from './api'

export type Message =
  | { id: string; role: 'user'; text: string; at: number }
  | { id: string; role: 'assistant'; decision: Decision; at: number }
  | { id: string; role: 'reply'; text: string; at: number } // réponse en texte simple
  | { id: string; role: 'error'; text: string; at: number }

export interface Conversation {
  id: string
  title: string
  createdAt: number
  updatedAt: number
  messages: Message[]
}

const STORAGE_KEY = 'marketgpt.conversations.v1'
const MODEL_KEY = 'marketgpt.chat-model'

function loadModel(): ChatModelId {
  try {
    return localStorage.getItem(MODEL_KEY) === 'specialized' ? 'specialized' : 'original'
  } catch {
    return 'original'
  }
}

function load(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Conversation[]) : []
  } catch {
    return []
  }
}

export const state = reactive({
  conversations: load(),
  activeId: null as string | null,
  pending: {} as Record<string, boolean>,
  steps: {} as Record<string, ChatStep>, // étape en cours, seulement pour une décision
  model: loadModel(), // modèle choisi dans le chat, mémorisé dans le navigateur
})

watch(
  () => state.model,
  (value) => {
    try {
      localStorage.setItem(MODEL_KEY, value)
    } catch {
      /* stockage indisponible : le choix reste en mémoire */
    }
  },
)

watch(
  () => state.conversations,
  (value) => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
    } catch {
      /* stockage indisponible (navigation privée) : l'historique reste en mémoire */
    }
  },
  { deep: true },
)

export function uid(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export const activeConversation = computed(
  () => state.conversations.find((c) => c.id === state.activeId) ?? null,
)

export function startNewConversation() {
  state.activeId = null
}

export function selectConversation(id: string) {
  state.activeId = id
}

export function removeConversation(id: string) {
  state.conversations = state.conversations.filter((c) => c.id !== id)
  if (state.activeId === id) state.activeId = null
}

/** Conversation active, créée à la volée au premier message. */
export function ensureConversation(firstQuestion: string): Conversation {
  const existing = activeConversation.value
  if (existing) return existing
  const now = Date.now()
  const id = uid()
  state.conversations.unshift({
    id,
    title: firstQuestion.length > 60 ? `${firstQuestion.slice(0, 57)}…` : firstQuestion,
    createdAt: now,
    updatedAt: now,
    messages: [],
  })
  state.activeId = id
  return state.conversations[0]
}

export function pushMessage(conversationId: string, message: Message) {
  const conv = state.conversations.find((c) => c.id === conversationId)
  if (!conv) return
  conv.messages.push(message)
  conv.updatedAt = message.at
}

export function lastAction(conv: Conversation): Action | null {
  for (let i = conv.messages.length - 1; i >= 0; i--) {
    const m = conv.messages[i]
    if (m.role === 'assistant') return m.decision.action
  }
  return null
}
