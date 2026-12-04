<script setup lang="ts">
// Squelette de chat minimal : à styliser / découper en composants (tâche 6, Adam).
import { ref } from 'vue'
import { ask, type Decision } from './api'

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; decision: Decision }
  | { role: 'error'; text: string }

const LABELS = { buy: 'Acheter', sell: 'Vendre', hold: 'Conserver' } as const

const messages = ref<Message[]>([])
const input = ref('')
const loading = ref(false)

async function send() {
  const question = input.value.trim()
  if (!question || loading.value) return
  messages.value.push({ role: 'user', text: question })
  input.value = ''
  loading.value = true
  try {
    messages.value.push({ role: 'assistant', decision: await ask(question) })
  } catch (e) {
    messages.value.push({ role: 'error', text: (e as Error).message })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="chat">
    <h1>MarketGPT</h1>
    <p class="hint">Aide à la décision expérimentale — pas un conseil financier.</p>

    <section class="messages">
      <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
        <template v-if="m.role === 'assistant'">
          <strong :class="m.decision.action">{{ LABELS[m.decision.action] }}</strong>
          {{ m.decision.ticker }} au {{ m.decision.as_of }} ({{ m.decision.horizon_days }} j)
          — confiance {{ Math.round(m.decision.confidence * 100) }} %
          <p>{{ m.decision.justification }}</p>
          <ul v-if="m.decision.key_factors.length">
            <li v-for="f in m.decision.key_factors" :key="f">{{ f }}</li>
          </ul>
          <small>{{ m.decision.disclaimer }}</small>
        </template>
        <template v-else>{{ m.text }}</template>
      </div>
      <div v-if="loading" class="msg assistant">Analyse en cours…</div>
    </section>

    <form @submit.prevent="send">
      <input v-model="input" placeholder="Ex : SPY au 2025-03-14, j'achète ou je vends ?" />
      <button :disabled="loading">Envoyer</button>
    </form>
  </main>
</template>

<style>
body { margin: 0; font-family: system-ui, sans-serif; background: #f6f7f9; color: #1a1a1a; }
.chat { max-width: 720px; margin: 0 auto; padding: 16px; }
.hint { color: #666; font-size: 0.9em; }
.messages { display: flex; flex-direction: column; gap: 8px; margin: 16px 0; }
.msg { padding: 10px 14px; border-radius: 10px; background: white; }
.msg.user { align-self: flex-end; background: #dbeafe; }
.msg.error { background: #fee2e2; }
.buy { color: #15803d; } .sell { color: #b91c1c; } .hold { color: #a16207; }
form { display: flex; gap: 8px; }
input { flex: 1; padding: 10px; border: 1px solid #ccc; border-radius: 8px; }
button { padding: 10px 16px; border-radius: 8px; border: none; background: #1d4ed8; color: white; }
small { color: #777; }
</style>
