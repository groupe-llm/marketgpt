<script setup lang="ts">
import { computed, ref } from 'vue'
import { ACTION_LABELS } from '../api'
import {
  type Conversation,
  lastAction,
  removeConversation,
  selectConversation,
  startNewConversation,
  state,
} from '../store'

defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const search = ref('')
const DAY = 86_400_000

const groups = computed(() => {
  const q = search.value.trim().toLowerCase()
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const t = today.getTime()
  const buckets: { label: string; items: Conversation[] }[] = [
    { label: "Aujourd'hui", items: [] },
    { label: 'Hier', items: [] },
    { label: '7 derniers jours', items: [] },
    { label: 'Plus ancien', items: [] },
  ]
  const list = state.conversations
    .filter((c) => !q || c.title.toLowerCase().includes(q))
    .sort((a, b) => b.updatedAt - a.updatedAt)
  for (const c of list) {
    const i = c.updatedAt >= t ? 0 : c.updatedAt >= t - DAY ? 1 : c.updatedAt >= t - 7 * DAY ? 2 : 3
    buckets[i].items.push(c)
  }
  return buckets.filter((b) => b.items.length)
})

function pick(id: string) {
  selectConversation(id)
  emit('close')
}

function fresh() {
  startNewConversation()
  emit('close')
}
</script>

<template>
  <aside class="sidebar" :class="{ open }">
    <div class="brand">
      <span class="name">Conversations</span>
      <button class="icon-btn close" aria-label="Fermer l'historique" @click="emit('close')">
        ✕
      </button>
    </div>

    <button class="new" @click="fresh"><span aria-hidden="true">＋</span> Nouvelle analyse</button>

    <label class="search">
      <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
        <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2" />
        <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
      <input
        v-model="search"
        type="search"
        placeholder="Rechercher"
        aria-label="Rechercher une conversation"
      />
    </label>

    <nav class="history" aria-label="Historique des conversations">
      <p v-if="!state.conversations.length" class="empty">Tes analyses apparaîtront ici.</p>
      <p v-else-if="!groups.length" class="empty">Aucun résultat.</p>

      <section v-for="g in groups" :key="g.label">
        <h3>{{ g.label }}</h3>
        <ul>
          <li v-for="c in g.items" :key="c.id" :class="{ active: c.id === state.activeId }">
            <button class="item" @click="pick(c.id)">
              <span
                class="dot"
                :data-action="lastAction(c) ?? 'none'"
                :title="lastAction(c) ? ACTION_LABELS[lastAction(c)!] : 'Pas encore de réponse'"
              />
              <span class="title">{{ c.title }}</span>
              <span v-if="state.pending[c.id]" class="spinner" aria-label="En cours" />
            </button>
            <button
              class="icon-btn del"
              aria-label="Supprimer la conversation"
              @click.stop="removeConversation(c.id)"
            >
              <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
                <path
                  d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </li>
        </ul>
      </section>
    </nav>

    <footer class="foot">Historique enregistré dans ce navigateur uniquement.</footer>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  padding: 16px 12px;
  background: var(--sidebar);
  border-right: 1px solid var(--border);
  min-width: 0;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 6px 8px;
}
.logo {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--accent);
  color: var(--accent-ink);
}
.name {
  font-weight: 600;
  letter-spacing: -0.01em;
  font-size: 16px;
}
.close {
  margin-left: auto;
  display: none;
}
.new {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid var(--border-strong);
  background: var(--panel);
  color: var(--text);
  font-weight: 600;
  cursor: pointer;
}
.new:hover {
  border-color: var(--accent-line);
}
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 10px;
  border-radius: 10px;
  background: var(--field);
  color: var(--muted);
}
.search input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  padding: 9px 0;
  font: inherit;
  font-size: 13.5px;
  outline: none;
}
.history {
  flex: 1;
  overflow-y: auto;
  margin: 0 -4px;
  padding: 0 4px;
}
.empty {
  color: var(--muted);
  font-size: 13px;
  padding: 8px 6px;
}
h3 {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
  margin: 14px 6px 6px;
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  position: relative;
  display: flex;
  align-items: center;
  border-radius: 10px;
}
li:hover,
li.active {
  background: var(--hover);
}
li.active .title {
  color: var(--text);
  font-weight: 600;
}
.item {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 8px;
  border: 0;
  background: transparent;
  color: var(--text-2);
  font: inherit;
  font-size: 13.5px;
  text-align: left;
  cursor: pointer;
}
.title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--track);
}
.dot[data-action='buy'] {
  background: var(--buy);
}
.dot[data-action='sell'] {
  background: var(--sell);
}
.dot[data-action='hold'] {
  background: var(--hold);
}
.del {
  opacity: 0;
  margin-right: 4px;
}
li:hover .del,
li.active .del,
.del:focus-visible {
  opacity: 1;
}
.spinner {
  flex: none;
  margin-left: auto;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid var(--track);
  border-top-color: var(--accent-line);
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.foot {
  font-size: 11.5px;
  color: var(--muted);
  padding: 8px 6px 0;
  border-top: 1px solid var(--border);
}

@media (max-width: 860px) {
  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(300px, 86vw);
    z-index: 30;
    transform: translateX(-100%);
    transition: transform 0.22s ease;
    box-shadow: var(--shadow);
  }
  .sidebar.open {
    transform: none;
  }
  .close {
    display: grid;
  }
  .del {
    opacity: 1;
  }
}
</style>
