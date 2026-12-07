<script setup lang="ts">
import { computed, ref } from 'vue'
import { names, number, percent, pretty, variants, type Report } from '../experiment'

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
      <pre>{{ pretty({ models: run.manifest.models, training: run.manifest.training }) }}</pre>
    </details>
  </section>
</template>
