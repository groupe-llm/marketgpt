<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { ACTION_LABELS, type Decision } from '../api'

import { research, type Snapshot } from '../research'
const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ decision: Decision }>()

// Le Qwen fine-tuné ne donne pas de confiance : la jauge disparaît plutôt qu'afficher un chiffre.
const confidence = computed(() => props.decision.confidence ?? null)
const pct = computed(() => Math.round((confidence.value ?? 0) * 100))
const segments = computed(() => Math.round((confidence.value ?? 0) * 10))
const date = computed(() =>
  new Date(`${props.decision.as_of}T12:00:00`).toLocaleDateString('fr-FR', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }),
)
const glyph = computed(() => ({ buy: '▲', sell: '▼', hold: '◆' })[props.decision.action])
const snapshot = ref<Snapshot>()
const pending = ref(false)
const requested = ref(false)
const error = ref('')
let sequence = 0
watch(
  () => props.decision.as_of,
  () => {
    sequence++
    snapshot.value = undefined
    pending.value = false
    requested.value = false
    error.value = ''
  },
)
async function loadObservations() {
  const token = ++sequence
  requested.value = true
  pending.value = true
  error.value = ''
  try {
    const data = await research<Snapshot>(
      'intelligence?day=' + encodeURIComponent(props.decision.as_of) + '&source=team',
    )
    if (token === sequence) snapshot.value = data
  } catch (e) {
    if (token === sequence) error.value = String(e)
  } finally {
    if (token === sequence) pending.value = false
  }
}
</script>

<template>
  <article class="card" :data-action="decision.action">
    <header class="card-head">
      <div class="verdict">
        <span class="glyph" aria-hidden="true">{{ glyph }}</span>
        <div>
          <div class="eyebrow">
            {{ decision.model ?? decision.displaySource ?? 'Recommandation' }}
          </div>
          <div class="action">{{ ACTION_LABELS[decision.action] }}</div>
        </div>
      </div>
      <div class="meta">
        <span class="pill mono">{{ decision.ticker }}</span>
        <span class="pill">{{ date }}</span>
        <span class="pill">{{ decision.horizon_days }} j de bourse</span>
      </div>
    </header>

    <div v-if="confidence !== null" class="confidence">
      <div class="conf-label">
        <span>Confiance déclarée · non calibrée</span>
        <span class="mono">{{ pct }} %</span>
      </div>
      <div class="bar" role="meter" :aria-valuenow="pct" aria-valuemin="0" aria-valuemax="100">
        <span v-for="i in 10" :key="i" :class="{ on: i <= segments }" />
      </div>
    </div>

    <p class="why">{{ decision.justification }}</p>

    <ul v-if="decision.key_factors.length" class="factors">
      <li v-for="f in decision.key_factors" :key="f">{{ f }}</li>
    </ul>

    <ul v-if="decision.notes?.length" class="notes">
      <li v-for="n in decision.notes" :key="n">{{ n }}</li>
    </ul>

    <details class="observations">
      <summary>Graphique de contexte (sans nouvel appel LLM)</summary>
      <p>
        Observation consultée séparément ; elle ne constitue pas un enregistrement des entrées
        exactes de cette réponse.
      </p>
      <button v-if="!snapshot" type="button" :disabled="pending" @click="loadObservations">
        {{ pending ? 'Chargement…' : requested ? 'Réessayer' : 'Charger les cours' }}
      </button>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="snapshot">
        <small>{{ snapshot.source }} · {{ snapshot.cutoff }}</small>
        <Chart
          v-if="snapshot.history.length"
          :dates="snapshot.history.map((p) => p.session)"
          :series="[{ name: 'SPY', values: snapshot.history.map((p) => p.close) }]"
          compact
          label="Clôtures observées de SPY"
        />
        <p v-else>Aucun cours disponible.</p>
      </template>
    </details>
    <a :href="'#intelligence?day=' + decision.as_of">Inspecter les observations du {{ date }}</a>
    <footer class="disclaimer">{{ decision.disclaimer }}</footer>
  </article>
</template>

<style scoped>
.card {
  --tone: var(--hold);
  --tone-soft: var(--hold-soft);
  position: relative;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 20px 22px 16px;
  overflow: hidden;
  max-width: min(720px, 100%);
}
.card[data-action='buy'] {
  --tone: var(--buy);
  --tone-soft: var(--buy-soft);
}
.card[data-action='sell'] {
  --tone: var(--sell);
  --tone-soft: var(--sell-soft);
}
.card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 4px;
  background: var(--tone);
}
.card-head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.verdict {
  display: flex;
  align-items: center;
  gap: 14px;
}
.glyph {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--tone-soft);
  color: var(--tone);
  font-size: 18px;
}
.eyebrow {
  font-size: 11px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--muted);
}
.action {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--tone);
  line-height: 1.1;
}
.meta {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  align-items: flex-start;
}
.pill {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  color: var(--muted);
  white-space: nowrap;
}
.confidence {
  margin: 18px 0 14px;
}
.conf-label {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 6px;
}
.bar {
  display: grid;
  grid-template-columns: repeat(10, 1fr);
  gap: 4px;
}
.bar span {
  height: 6px;
  border-radius: 3px;
  background: var(--track);
}
.bar span.on {
  background: var(--tone);
}
.why {
  margin: 0;
  line-height: 1.6;
}
.factors {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  list-style: none;
  padding: 0;
  margin: 14px 0 0;
}
.factors li {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 8px;
  background: var(--tone-soft);
  color: var(--text);
}
.notes {
  margin: 12px 0 0;
  padding-left: 18px;
  font-size: 12px;
  color: var(--muted);
}
.notes li + li {
  margin-top: 3px;
}
.disclaimer {
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px dashed var(--border);
  font-size: 11.5px;
  color: var(--muted);
}
</style>
