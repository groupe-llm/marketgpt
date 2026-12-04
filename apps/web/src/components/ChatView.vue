<script setup lang="ts">
import ModelComparison from "./ModelComparison.vue"
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { chat } from '../api'
import { activeConversation, ensureConversation, pushMessage, state, uid } from '../store'
import DecisionCard from './DecisionCard.vue'

const emit = defineEmits<{ 'open-sidebar': [] }>()

const input = ref('')
const scroller = ref<HTMLElement | null>(null)
const textarea = ref<HTMLTextAreaElement | null>(null)

const conv = activeConversation
const messages = computed(() => conv.value?.messages ?? [])
const busy = computed(() => (conv.value ? !!state.pending[conv.value.id] : false))

const SUGGESTIONS = [
  { label: 'Mi-mars 2025', q: "SPY au 2025-03-14, j'achète ou je vends ?" },
  { label: 'Sur un mois', q: 'SPY au 02/06/2025, je garde sur un mois ?' },
  { label: 'Rentrée 2025', q: 'SPY au 2025-09-01 : achat, vente ou on attend ?' },
  { label: 'Pour demain', q: 'SPY au 2025-11-20, quelle position pour demain ?' },
]

// Étapes affichées pendant l'analyse (reflètent le vrai pipeline).
const STEPS = ['Lecture du marché', 'Tri des actualités', 'Consultation du modèle']
const step = ref(0)
let timer: number | undefined
watch(busy, (b) => {
  window.clearInterval(timer)
  step.value = 0
  if (b) timer = window.setInterval(() => (step.value = Math.min(step.value + 1, STEPS.length - 1)), 900)
})
onBeforeUnmount(() => window.clearInterval(timer))

async function scrollToEnd() {
  await nextTick()
  scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' })
}
watch(() => [messages.value.length, busy.value], scrollToEnd)
watch(() => state.activeId, async () => {
  await nextTick()
  scroller.value?.scrollTo({ top: scroller.value.scrollHeight })
  textarea.value?.focus()
})

function autosize() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 180)}px`
}

async function send(text?: string) {
  const question = (text ?? input.value).trim()
  if (!question || busy.value) return
  const c = ensureConversation(question)
  const id = c.id
  pushMessage(id, { id: uid(), role: 'user', text: question, at: Date.now() })
  input.value = ''
  await nextTick()
  autosize()
  state.pending[id] = true
  try {
    const reply = await chat(question)
    if (reply.kind === 'decision') {
      pushMessage(id, { id: uid(), role: 'assistant', decision: reply.decision, at: Date.now() })
    } else {
      pushMessage(id, { id: uid(), role: 'reply', text: reply.text, at: Date.now() })
    }
  } catch (e) {
    pushMessage(id, { id: uid(), role: 'error', text: (e as Error).message, at: Date.now() })
  } finally {
    delete state.pending[id]
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

const time = (at: number) => new Date(at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <section class="chat">
    <header class="topbar">
      <button class="icon-btn menu" aria-label="Ouvrir l'historique" @click="emit('open-sidebar')">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
      </button>
      <h2>{{ conv?.title ?? 'Nouvelle analyse' }}</h2>
      <span class="badge"><span class="live" /> SPY · S&amp;P 500</span>
    </header>

    <div ref="scroller" class="scroll">
<ModelComparison/>
      <!-- Écran d'accueil -->
      <div v-if="!messages.length" class="welcome">
        <div class="kicker">Aide à la décision · expérimental</div>
        <h1>Acheter, vendre<br />ou <em>attendre&nbsp;?</em></h1>
        <p class="lede">
          Donne une date. MarketGPT lit l'état du S&amp;P 500 et les actualités
          <strong>disponibles ce jour-là</strong>, puis propose une position argumentée.
        </p>
        <div class="suggestions">
          <button v-for="s in SUGGESTIONS" :key="s.q" class="suggestion" @click="send(s.q)">
            <span class="s-label">{{ s.label }}</span>
            <span class="s-q">{{ s.q }}</span>
          </button>
        </div>
      </div>

      <!-- Fil de discussion -->
      <ol v-else class="thread">
        <li v-for="m in messages" :key="m.id" :class="['row', m.role]">
          <template v-if="m.role === 'user'">
            <div class="bubble">{{ m.text }}</div>
            <time>{{ time(m.at) }}</time>
          </template>
          <template v-else-if="m.role === 'assistant'">
            <DecisionCard :decision="m.decision" />
            <time>{{ time(m.at) }}</time>
          </template>
          <template v-else-if="m.role === 'reply'">
            <div class="bubble">{{ m.text }}</div>
            <time>{{ time(m.at) }}</time>
          </template>
          <div v-else class="error" role="alert">
            <strong>Impossible d'analyser.</strong> {{ m.text }}
          </div>
        </li>

        <li v-if="busy" class="row assistant">
          <div class="thinking" aria-live="polite">
            <div v-for="(s, i) in STEPS" :key="s" class="step" :class="{ done: i < step, now: i === step }">
              <span class="tick" />{{ s }}
            </div>
          </div>
        </li>
      </ol>
    </div>

    <form class="composer" @submit.prevent="send()">
      <div class="field">
        <textarea
          ref="textarea"
          v-model="input"
          rows="1"
          placeholder="Ex : SPY au 2025-03-14, j'achète ou je vends ?"
          aria-label="Ta question"
          @input="autosize"
          @keydown="onKey"
        />
        <button class="send" :disabled="!input.trim() || busy" aria-label="Envoyer">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" /></svg>
        </button>
      </div>
      <p class="hint">Entrée pour envoyer · Maj + Entrée pour aller à la ligne · Pas un conseil financier.</p>
    </form>
  </section>
</template>

<style scoped>
.chat { display: flex; flex-direction: column; height: 100%; min-width: 0; }

.topbar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 24px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-glass);
  backdrop-filter: blur(10px);
}
.topbar h2 {
  flex: 1;
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.menu { display: none; }
.badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  color: var(--muted);
  padding: 5px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  white-space: nowrap;
}
.live { width: 7px; height: 7px; border-radius: 50%; background: var(--accent-line); box-shadow: 0 0 0 3px var(--accent-soft); }

.scroll { flex: 1; overflow-y: auto; padding: 28px 24px 12px; }

/* Accueil */
.welcome { max-width: 720px; margin: 6vh auto 0; }
.kicker { font-size: 12px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--accent-line); font-weight: 600; }
h1 {
  font-size: clamp(34px, 6vw, 56px);
  line-height: 1.02;
  letter-spacing: -0.035em;
  margin: 14px 0 16px;
}
h1 em { font-style: normal; color: var(--accent-line); }
.lede { color: var(--text-2); font-size: 16px; line-height: 1.6; max-width: 560px; margin: 0 0 28px; }
.suggestions { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.suggestion {
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: left;
  padding: 14px 16px;
  border-radius: 14px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text);
  font: inherit;
  cursor: pointer;
  transition: border-color 0.15s, transform 0.15s;
}
.suggestion:hover { border-color: var(--accent-line); transform: translateY(-1px); }
.s-label { font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.s-q { font-size: 14px; }

/* Fil */
.thread { list-style: none; margin: 0 auto; padding: 0; max-width: 760px; display: flex; flex-direction: column; gap: 18px; }
.row { display: flex; flex-direction: column; gap: 4px; }
.row.user { align-items: flex-end; }
.row.reply { align-items: flex-start; }
.row.reply .bubble {
  border-radius: 16px 16px 16px 4px;
  background: var(--panel);
  color: var(--text);
  border: 1px solid var(--border);
}
.bubble {
  max-width: 80%;
  padding: 11px 15px;
  border-radius: 16px 16px 4px 16px;
  background: var(--user-bubble);
  color: var(--user-ink);
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
time { font-size: 11px; color: var(--muted); padding: 0 4px; }
.error {
  padding: 12px 16px;
  border-radius: 14px;
  border: 1px solid var(--sell-line);
  background: var(--sell-soft);
  font-size: 14px;
  max-width: 620px;
}
.thinking {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 18px;
  border-radius: 18px;
  border: 1px dashed var(--border-strong);
  max-width: 320px;
  font-size: 13.5px;
  color: var(--muted);
}
.step { display: flex; align-items: center; gap: 10px; transition: color 0.2s; }
.step.now { color: var(--text); }
.step.done { color: var(--text-2); }
.tick { width: 10px; height: 10px; border-radius: 50%; border: 2px solid var(--track); }
.step.now .tick { border-color: var(--accent-line); border-top-color: transparent; animation: spin 0.8s linear infinite; }
.step.done .tick { background: var(--accent-line); border-color: var(--accent-line); }
@keyframes spin { to { transform: rotate(360deg); } }

/* Saisie */
.composer { padding: 10px 24px 18px; }
.field {
  max-width: 760px;
  margin: 0 auto;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 16px;
  border-radius: 18px;
  border: 1px solid var(--border-strong);
  background: var(--panel);
  box-shadow: var(--shadow-soft);
}
.field:focus-within { border-color: var(--accent-line); }
textarea {
  flex: 1;
  resize: none;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--text);
  font: inherit;
  font-size: 15px;
  line-height: 1.5;
  padding: 8px 0;
  max-height: 180px;
}
.send {
  flex: none;
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  border: 0;
  background: var(--accent);
  color: var(--accent-ink);
  cursor: pointer;
}
.send:disabled { background: var(--track); color: var(--muted); cursor: default; }
.hint { max-width: 760px; margin: 8px auto 0; font-size: 11.5px; color: var(--muted); text-align: center; }

@media (max-width: 860px) {
  .menu { display: grid; }
  .topbar { padding: 12px 16px; }
  .scroll { padding: 20px 16px 8px; }
  .composer { padding: 8px 16px 14px; }
  .badge { display: none; }
  .bubble { max-width: 92%; }
}
</style>
