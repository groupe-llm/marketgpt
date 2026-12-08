<script setup lang="ts">
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import { number, percent, pretty, type Overview, type Report, type Summary } from '../experiment'
import { finite, lossOption, record, scalarOption, trainingSeries } from '../plots'
import { research } from '../research'

const Plot = defineAsyncComponent(() => import('./Plot.vue'))
const props = defineProps<{ run: Report; history: Summary[] }>()
const training = computed(() => props.run.manifest.training)
const series = computed(() => trainingSeries(training.value?.logs))
const config = computed(() => record(training.value?.config))
const log = ref(false)
const selected = ref('')
const other = shallowRef<Overview>()
const loading = ref(false)
const error = ref('')

watch(selected, async (id, _, onCleanup) => {
  let current = true
  onCleanup(() => {
    current = false
  })
  other.value = undefined
  loading.value = !!id
  error.value = ''
  if (!id) return
  try {
    const result = await research<Overview>(`experiments/${encodeURIComponent(id)}/summary?logs=0`)
    if (current) other.value = result
  } catch (e) {
    if (current) error.value = String(e)
  } finally {
    if (current) loading.value = false
  }
})

const otherTraining = computed(() => other.value?.manifest.training)
const otherConfig = computed(() => record(otherTraining.value?.config))
const configKeys = computed(() => [
  ...new Set([...Object.keys(config.value), ...Object.keys(otherConfig.value)]),
])
const otherName = computed(
  () => props.history.find((h) => h.id === selected.value)?.name ?? selected.value,
)
const comparison = computed(() =>
  otherTraining.value
    ? {
        name: `${otherName.value} (rang ${otherConfig.value.rank ?? '—'}, max_length ${otherConfig.value.max_length ?? '—'})`,
        series: trainingSeries(otherTraining.value.logs),
      }
    : undefined,
)
const losses = computed(() => lossOption(series.value, log.value, comparison.value))
function hasValue(values: (number | null)[]) {
  return values.some((v) => v !== null)
}
const hasLoss = computed(() =>
  [series.value, comparison.value?.series].some(
    (s) => s && (hasValue(s.loss) || s.evalSteps.length),
  ),
)
const scalars = computed(() =>
  [
    { label: 'Taux d’apprentissage', values: series.value.lr },
    { label: 'Norme du gradient', values: series.value.grad },
  ].map((s) => ({
    label: s.label,
    available: hasValue(s.values),
    option: scalarOption(series.value.steps, s.values, s.label),
  })),
)

function configValue(v: unknown) {
  if (v == null) return '—'
  if (typeof v === 'boolean') return v ? 'Oui' : 'Non'
  return Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? pretty(v) : String(v)
}
const cards = computed(() => {
  const t = training.value
  const lastLoss = series.value.loss.filter((v) => v !== null).at(-1)
  const evalLoss = finite(record(t?.validation).eval_loss) ?? series.value.evalLoss.at(-1)
  const trained = finite(t?.trainable),
    total = finite(t?.total),
    bytes = finite(t?.peak_bytes)
  const duration = finite(t?.elapsed_s)
  return [
    {
      label: 'Dernière perte d’entraînement',
      value: number(lastLoss, 3),
      detail: `Moyenne du Trainer : ${number(finite(t?.training_loss), 3)}`,
    },
    { label: 'Dernière perte de validation', value: number(evalLoss, 3) },
    {
      label: 'Perplexité de validation',
      value: number(evalLoss == null ? null : finite(Math.exp(evalLoss))),
      detail: 'Exponentielle de la perte de validation',
    },
    {
      label: 'Paramètres entraînables',
      value: number(trained, 0),
      detail: `${percent(trained !== null && total && total > 0 ? trained / total : null)} du modèle`,
    },
    { label: 'Tokens vus', value: number(finite(t?.tokens), 0) },
    { label: 'Durée d’entraînement', value: duration === null ? '—' : `${number(duration, 1)} s` },
    {
      label: 'Mémoire GPU de pointe',
      value: bytes === null ? '—' : `${number(bytes / 2 ** 30)} GiB`,
    },
    {
      label: 'Exemples',
      value: `${number(finite(t?.train_examples), 0)} / ${number(finite(t?.validation_examples), 0)}`,
      detail: 'Entraînement / validation',
    },
  ]
})
</script>
<template>
  <section v-if="!training" class="box">
    <h2>Entraînement</h2>
    <p>Aucun journal d'entraînement associé à cette expérience.</p>
  </section>
  <template v-else>
    <div class="cards">
      <article v-for="card in cards" :key="card.label">
        <h3>{{ card.label }}</h3>
        <strong>{{ card.value }}</strong>
        <small v-if="card.detail">{{ card.detail }}</small>
      </article>
    </div>
    <section class="box">
      <div class="section-head">
        <div>
          <div class="eyebrow">AJUSTEMENT LORA · QWEN</div>
          <h2>Pertes d’entraînement et de validation</h2>
        </div>
        <label
          >Ajouter une expérience
          <select v-model="selected">
            <option value="">Sans comparaison</option>
            <option v-for="h in history" :key="h.id" :value="h.id">{{ h.name }}</option>
          </select>
        </label>
      </div>
      <p v-if="loading" role="status">Chargement du journal…</p>
      <p v-else-if="error" role="alert" class="issue">{{ error }}</p>
      <p v-else-if="other && !otherTraining">
        L’expérience ajoutée ne contient pas de journal d’entraînement.
      </p>
      <p
        v-else-if="
          comparison && !hasValue(comparison.series.loss) && !comparison.series.evalSteps.length
        "
      >
        Aucune perte par pas dans le journal de l’expérience ajoutée.
      </p>
      <label><input v-model="log" type="checkbox" /> Échelle logarithmique</label>
      <Plot v-if="hasLoss" :option="losses" label="Pertes par pas d’optimisation" />
      <p v-else>Aucune perte par pas dans le journal.</p>
      <small
        >La moyenne mobile exponentielle (α = 0,1) lisse la perte brute. Les repères verticaux
        indiquent les fins d’époque de l’expérience affichée ; les tirets correspondent à
        l’expérience ajoutée. Une perte de validation qui remonte alors que la perte d’entraînement
        baisse peut signaler un surapprentissage, pas une baisse démontrée du rendement.</small
      >
    </section>
    <div class="pair">
      <section v-for="s in scalars" :key="s.label" class="box">
        <h2>{{ s.label }}</h2>
        <Plot v-if="s.available" :option="s.option" :label="s.label" />
        <p v-else>Mesure absente du journal.</p>
      </section>
    </div>
    <section class="box">
      <h2>Hyperparamètres</h2>
      <div v-if="configKeys.length" class="scroll">
        <table>
          <thead>
            <tr>
              <th>Paramètre</th>
              <th>{{ run.manifest.design.name }}</th>
              <th v-if="otherTraining">{{ otherName }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="key in configKeys" :key="key">
              <th>{{ key }}</th>
              <td>{{ configValue(config[key]) }}</td>
              <td v-if="otherTraining">{{ configValue(otherConfig[key]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else>Aucun hyperparamètre enregistré.</p>
    </section>
  </template>
  <details class="box">
    <summary>Entraînement et identité des modèles</summary>
    <pre>{{ pretty({ models: run.manifest.models, training: run.manifest.training }) }}</pre>
  </details>
</template>
