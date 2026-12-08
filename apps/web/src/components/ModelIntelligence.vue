<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { names, number, percent, pretty, variants, type Report } from '../experiment'
import { confusionCounts, confusionOption, rollingOption } from '../plots'

const Plot = defineAsyncComponent(() => import('./Plot.vue'))
const props = defineProps<{ run: Report }>()
const example = ref(0)
const fixed = computed(() => props.run.days[example.value])
const matrices = computed(() => {
  const counts = variants.map((v) => confusionCounts(props.run.days, v))
  const max = Math.max(1, ...counts.flat(2))
  return variants.map((v, i) => ({ name: names[v], option: confusionOption(counts[i], max) }))
})
const rolling = computed(() => rollingOption(props.run.days))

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
  <section class="box">
    <div class="eyebrow">DIRECTION · ENTRÉES IDENTIQUES</div>
    <h2>Matrices de confusion</h2>
    <p>
      Chaque ligne correspond à la direction observée de SPY, chaque colonne à une prédiction. La
      diagonale compte les directions exactes ; « Aucune » signale une direction manquante.
    </p>
    <div class="pair">
      <div v-for="matrix in matrices" :key="matrix.name">
        <h3>{{ matrix.name }}</h3>
        <Plot :option="matrix.option" :label="`Matrice de confusion · ${matrix.name}`" />
      </div>
    </div>
    <small
      >Survolez une case pour lire sa part des séances de la ligne. Les deux matrices utilisent la
      même échelle de couleur.</small
    >
  </section>
  <section class="box">
    <div class="eyebrow">DIRECTION · ÉVOLUTION PAR SÉANCE</div>
    <h2>Exactitude glissante sur 20 séances</h2>
    <Plot
      v-if="run.days.length >= 20"
      :option="rolling"
      label="Exactitude directionnelle sur 20 séances"
    />
    <p v-else>{{ run.days.length }} séance(s) sur les 20 nécessaires à la première fenêtre.</p>
    <small
      >Pour chaque fenêtre de 20 séances, seules les directions prédites entrent dans le calcul.
      Sans prédiction, il n’y a pas de point. Les tirets marquent le repère de 50 %.</small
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
        <pre>{{ fixed.fixed[v]?.raw ?? 'Aucune réponse' }}</pre>
        <details>
          <summary>Contrôles</summary>
          <pre>{{ pretty(fixed.fixed[v]?.checks ?? {}) }}</pre>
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
  </section>
</template>
