<script setup lang="ts">
import { computed } from 'vue'
import { ACTION_LABELS, type Decision } from '../api'

const props = defineProps<{ decision: Decision }>()

const pct = computed(() => Math.round(props.decision.confidence * 100))
const segments = computed(() => Math.round(props.decision.confidence * 10))
const date = computed(() =>
  new Date(`${props.decision.as_of}T12:00:00`).toLocaleDateString('fr-FR', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }),
)
const glyph = computed(() => ({ buy: '▲', sell: '▼', hold: '◆' })[props.decision.action])
</script>

<template>
  <article class="card" :data-action="decision.action">
    <header class="card-head">
      <div class="verdict">
        <span class="glyph" aria-hidden="true">{{ glyph }}</span>
        <div>
          <div class="eyebrow">{{ decision.displaySource ?? 'Recommandation' }}</div>
          <div class="action">{{ ACTION_LABELS[decision.action] }}</div>
        </div>
      </div>
      <div class="meta">
        <span class="pill mono">{{ decision.ticker }}</span>
        <span class="pill">{{ date }}</span>
        <span class="pill">{{ decision.horizon_days }} j de bourse</span>
      </div>
    </header>

    <div class="confidence">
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
  max-width: 620px;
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
.disclaimer {
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px dashed var(--border);
  font-size: 11.5px;
  color: var(--muted);
}
</style>
