<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import {
  names,
  number,
  percent,
  pretty,
  statuses,
  strategies,
  variants,
  colors,
  type Manifest,
  type Report,
  type Summary,
} from '../experiment'
import { research } from '../research'

import { finite, type ChartSeries } from '../visualization/data'

const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ run?: Report; history: Summary[]; id: string; busy: boolean }>()
const emit = defineEmits<{
  command: [action: 'pause' | 'resume' | 'cancel']
  select: [id: string]
  inspect: []
}>()

const active = computed(() => !!props.run && ['queued', 'running'].includes(props.run.status))
/** Une cohorte « en cours » sans processus qui la tient : le worker s'est arrêté. */
const orphaned = computed(() => active.value && props.run?.worker_alive === false)
const progress = computed(() => props.run?.days.length ?? 0)
const total = computed(() => props.run?.manifest.dates.length ?? 0)
const others = computed(() =>
  props.history.filter((h) => h.status === 'completed' && h.id !== props.id),
)

const comparator = ref(''),
  compared = ref<Report>(),
  comparisonError = ref('')

watch([comparator, () => props.id], async () => {
  compared.value = undefined
  comparisonError.value = ''
  const key = comparator.value
  const current = props.run
  if (!key || !current || props.id === key) return
  try {
    const other = await research<Report>('experiments/' + key)
    if (comparator.value !== key) return
    const signature = (m: Manifest) =>
      JSON.stringify([
        m.dataset,
        typeof m.code === 'string' ? m.code : m.code.source_sha,
        m.models,
        m.dates,
        m.design.initial,
        m.design.fee_bps,
        m.design.slip_bps,
        m.design.min_trade ?? 0,
      ])
    if (signature(other.manifest) !== signature(current.manifest)) {
      comparisonError.value =
        "Méthode, hypothèses d'exécution, modèles ou dates différents : examiner chaque expérience séparément."
      return
    }
    compared.value = other
  } catch (e) {
    comparisonError.value = String(e)
  }
})

const dates = computed(() => props.run?.days.map((d) => d.day) ?? [])
const latency = computed<ChartSeries[]>(() =>
  variants.map((v) => ({
    name: names[v],
    color: colors[v],
    values: (props.run?.days ?? []).map((d) => {
      const p = d.strategies[v].inference
      return p && !p.cached ? finite(p.seconds) : null
    }),
  })),
)
const calls = computed<ChartSeries[]>(() =>
  variants.map((v) => ({
    name: names[v],
    color: colors[v],
    kind: 'bar',
    values: (props.run?.days ?? []).map((d) => {
      const p = d.strategies[v].inference
      return p && !p.cached ? finite(p.tokens_out) : null
    }),
  })),
)
const comparison = computed<ChartSeries[]>(() =>
  [props.run, compared.value].flatMap((run, i) =>
    run
      ? [
          {
            name: i === 0 ? 'Expérience active' : 'Comparaison',
            kind: 'bar' as const,
            values: strategies.map((s) => {
              const r = finite(run.metrics[s].total_return)
              return r === null ? null : 100 * r
            }),
          },
        ]
      : [],
  ),
)
function cancel() {
  if (window.confirm("Annuler l'expérience en conservant ses séances enregistrées ?"))
    emit('command', 'cancel')
}
</script>

<template>
  <section v-if="run" class="box">
    <div class="section-head">
      <h2>Suivi d'exécution</h2>
      <strong>{{ statuses[run.status] ?? run.status }}</strong>
    </div>
    <p>{{ run.detail }}</p>
    <p v-if="orphaned" role="alert" class="issue">
      Aucun processus ne fait avancer cette expérience (arrêt de l'API ou du worker). Cliquer sur «
      Reprendre » pour la relancer à partir de la dernière séance enregistrée.
    </p>
    <progress :value="progress" :max="total" />
    <p>
      {{ progress }} / {{ total }} séances · {{ number(total ? (100 * progress) / total : 0, 0) }} %
      · Dernière {{ run.days.at(-1)?.day ?? '—' }}
    </p>
    <p>
      Écoulé {{ number(run.performance.elapsed_seconds) }} s · Par séance
      {{ number(run.performance.checkpoint_seconds) }} s · Reste estimé
      {{ number(run.performance.eta_seconds) }} s · Mémoire GPU
      {{ run.performance.gpu_bytes ? number(run.performance.gpu_bytes / 1048576) + ' Mio' : '—' }}
      · Générations invalides {{ run.performance.failures }}
    </p>
    <p>
      {{ run.performance.calls }} générations mesurées · {{ run.performance.hits }} réponses en
      cache · {{ number(run.performance.seconds) }} s d'inférence ·
      {{ run.performance.tokens_in }} tokens en entrée / {{ run.performance.tokens_out }} en sortie
    </p>
    <div class="commands">
      <button v-if="active" :disabled="busy" @click="emit('command', 'pause')">Pause</button>
      <button
        v-if="['running', 'failed', 'paused', 'queued'].includes(run.status)"
        :disabled="busy || (active && !orphaned)"
        @click="emit('command', 'resume')"
      >
        {{ run.status === 'failed' ? 'Relancer la séance en échec' : 'Reprendre' }}
      </button>
      <button
        v-if="['paused', 'failed', 'running', 'queued'].includes(run.status)"
        :disabled="busy"
        @click="cancel"
      >
        Annuler
      </button>
      <button v-if="run.days.length" @click="emit('inspect')">Voir les résultats</button>
      <a v-if="run.status === 'completed'" :href="'/api/research/experiments/' + id + '/csv'"
        >Télécharger le CSV</a
      >
    </div>
    <details v-if="dates.length">
      <summary>Télémétrie enregistrée</summary>
      <h3>Latence des décisions de portefeuille, hors cache</h3>
      <Chart
        :dates="dates"
        :series="latency"
        unit="s"
        group="monitor"
        label="Durée mesurée des décisions"
      />
      <h3>Tokens générés, hors cache</h3>
      <Chart
        :dates="dates"
        :series="calls"
        unit="tokens"
        group="monitor"
        label="Tokens de sortie mesurés"
        compact
      />
    </details>
    <details>
      <summary>Journal d'exécution (50 dernières lignes)</summary>
      <pre>{{ pretty(run.logs) }}</pre>
    </details>
  </section>
  <section class="box">
    <h2>Historique des expériences</h2>
    <p v-if="!history.length">Aucune expérience enregistrée.</p>
    <button v-for="h in history" :key="h.id" class="history-row" @click="emit('select', h.id)">
      <b>{{ h.name }}</b><span
        >{{ h.created?.slice(0, 10) }} · {{ statuses[h.status] ?? h.status
        }}<small v-if="h.first"> · {{ h.first }} → {{ h.last }} · {{ h.dataset }}</small></span
      >
    </button>
  </section>
  <section v-if="run?.status === 'completed' && others.length" class="box">
    <h2>Comparer des expériences terminées</h2>
    <select v-model="comparator" aria-label="Expérience à comparer">
      <option value="">Choisir une expérience</option>
      <option v-for="h in others" :key="h.id" :value="h.id">
        {{ h.name }} · {{ h.id.slice(0, 10) }}
      </option>
    </select>
    <p v-if="comparisonError">{{ comparisonError }}</p>
    <Chart
      v-if="compared"
      :dates="strategies.map((s) => names[s])"
      :series="comparison"
      unit="%"
      :baseline="0"
      horizontal
      label="Comparaison des rendements entre expériences compatibles"
    />
    <div v-if="compared" class="scroll">
      <table>
        <thead>
          <tr>
            <th>Rendement</th>
            <th>Expérience active</th>
            <th>Comparaison</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in strategies" :key="s">
            <th>{{ names[s] }}</th>
            <td>{{ percent(run.metrics[s].total_return) }}</td>
            <td>{{ percent(compared.metrics[s].total_return) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
