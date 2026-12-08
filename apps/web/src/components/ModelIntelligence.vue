<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { colors, names, number, percent, pretty, variants, type Report } from '../experiment'

import { finite, type ChartSeries } from '../visualization/data'
const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ run: Report }>()
const example = ref(0)
const fixed = computed(() => props.run.days[example.value])

const checks = [
  ['adherence', 'Consignes respectées'],
  ['error_rate', "Taux d'erreur aux consignes"],
  ['fallback_rate', 'Décisions remplacées (réponse invalide)'],
  ['schema', 'Schéma JSON valide'],
  ['coherent', 'Action cohérente avec l’exposition'],
  ['grounded_ids', 'Indices cités existants'],
  ['risk_present', 'Risque mentionné'],
  ['coverage', 'Direction prédite'],
  ['accuracy', 'Direction exacte'],
] as const

const comparison = computed<ChartSeries[]>(() => variants.map(v => ({
  name: names[v], kind: 'bar', color: colors[v],
  values: checks.map(([key]) => {
    const value = finite(props.run.intelligence[v][key])
    return value === null ? null : value * 100
  }),
})))
const latency = computed<ChartSeries[]>(() => variants.map(v => ({
  name: names[v], color: colors[v], values: props.run.days.map(d => d.fixed[v]?.cached ? null : finite(d.fixed[v]?.seconds)),
})))
const throughput = computed<ChartSeries[]>(() => variants.map(v => ({
  name: names[v], color: colors[v], values: props.run.days.map(d => {
    const p = d.fixed[v], n = finite(p?.tokens_out), t = finite(p?.seconds)
    return !p || p.cached || n === null || t === null || t <= 0 ? null : n / t
  }),
})))
const training = computed(() => props.run.manifest.training)
const trainingLoss = computed<ChartSeries[]>(() => {
  const t = training.value
  const validation = t?.validation
  const loss = typeof validation === 'object' && validation !== null && 'eval_loss' in validation ? finite(validation.eval_loss) : null
  return [{ name: 'Loss finale rapportée', kind: 'bar', values: [finite(t?.training_loss), loss] }]
})
function difference(key: string) {
  const a = props.run.intelligence.original[key]
  const b = props.run.intelligence.specialized[key]
  return a != null && b != null ? number(100 * (b - a)) + ' pts' : '—'
}
</script>

<template>
  <section class="box">
    <div class="eyebrow">ÉVALUATION À ENTRÉES IDENTIQUES</div>
    <h2>Mêmes indices, même portefeuille</h2>
    <Chart :dates="checks.map(c => c[1])" :series="comparison" :bounds="[0, 100]" unit="%" horizontal label="Contrôles automatiques comparés" />
    <p>{{ run.days.length }} entrées communes enregistrées. L’exactitude est conditionnelle à la couverture directionnelle ; les identifiants cités ne prouvent pas à eux seuls la qualité du raisonnement.</p>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>Contrôle automatique</th>
            <th v-for="v in variants" :key="v">{{ names[v] }}</th>
            <th>Écart</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="[key, label] in checks" :key="key">
            <th>{{ label }}</th>
            <td v-for="v in variants" :key="v">{{ percent(run.intelligence[v][key]) }}</td>
            <td>{{ difference(key) }}</td>
          </tr>
          <tr>
            <th>Durée moyenne de génération</th>
            <td v-for="v in variants" :key="v">{{ number(run.intelligence[v].latency) }} s</td>
            <td>—</td>
          </tr>
        </tbody>
      </table>
    </div>
    <small
      >Une réponse invalide en portefeuille n'est pas appliquée : la position est conservée et la
      décision est comptée dans « Décisions remplacées ».</small
    >
  </section>
  <section class="box">
    <h2>Coût de génération</h2>
    <Chart :dates="run.days.map(d => d.day)" :series="latency" unit="s" label="Durée de génération à entrées fixes (hors cache)" group="model-diagnostics" />
    <Chart :dates="run.days.map(d => d.day)" :series="throughput" unit="tok/s" label="Débit de génération à entrées fixes (hors cache)" group="model-diagnostics" compact />
    <small>Les réponses en cache et les mesures absentes sont représentées par des lacunes, pas des zéros.</small>
  </section>
  <section v-if="fixed" class="box">
    <div class="section-head">
      <h2>Examiner un exemple</h2>
      <select v-model="example" aria-label="Séance évaluée">
        <option v-for="(d, i) in run.days" :key="d.day" :value="i">{{ d.day }}</option>
      </select>
    </div>
    <details>
      <summary>Entrée commune aux deux modèles</summary>
      <pre>{{ pretty(fixed.fixed_input) }}</pre>
    </details>
    <div class="pair">
      <div v-for="v in variants" :key="v">
        <h3>{{ names[v] }}</h3>
        <pre>{{ fixed.fixed[v].raw }}</pre>
        <details>
          <summary>Contrôles</summary>
          <pre>{{ pretty(fixed.fixed[v].checks) }}</pre>
        </details>
      </div>
    </div>
    <details>
      <summary>Référence du professeur · cible d'imitation</summary>
      <pre>{{ pretty(fixed.reference) }}</pre>
    </details>
  </section>
  <section class="box">
    <h2>Évaluation humaine</h2>
    <p v-if="!Object.keys(run.human ?? {}).length">
      Non notée. Évaluer l'appui sur les faits, l'interprétation du risque et de l'incertitude avec
      la grille en aveugle.
    </p>
    <template v-else>
      <p>{{ Object.keys(run.human ?? {}).length }} évaluations en aveugle enregistrées.</p>
      <pre v-if="fixed">{{ pretty(fixed.human ?? {}) }}</pre>
    </template>
    <details>
      <summary>Entraînement et identité des modèles</summary>
      <Chart v-if="training" :dates="['Apprentissage', 'Validation']" :series="trainingLoss" unit="" horizontal label="Pertes finales disponibles (pas une courbe d’apprentissage)" />
      <pre>{{ pretty({ models: run.manifest.models, training: run.manifest.training }) }}</pre>
    </details>
  </section>
</template>
