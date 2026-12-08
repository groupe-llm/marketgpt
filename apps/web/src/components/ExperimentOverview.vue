<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { colors, money, names, number, percent, strategies, type Report } from '../experiment'
import { metricBarsOption } from '../plots'

const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const Plot = defineAsyncComponent(() => import('./Plot.vue'))
const props = defineProps<{ run: Report }>()
const bars = computed(() => metricBarsOption(props.run.metrics))

const measures = {
  equity: 'Valeur du portefeuille',
  return: 'Rendement',
  drawdown: 'Repli depuis le sommet',
  exposure: 'Exposition',
} as const
type Measure = keyof typeof measures
const measure = ref<Measure>('equity')

const financial = [
  ['total_return', 'Rendement', '%'],
  ['pnl', 'Gain ou perte', '$'],
  ['max_drawdown', 'Repli maximal', '%'],
  ['volatility', 'Volatilité annualisée', '%'],
  ['sharpe', 'Ratio de Sharpe', ''],
  ['average_exposure', 'Exposition moyenne', '%'],
  ['turnover', 'Rotation', '×'],
  ['total_costs', "Coûts d'exécution", '$'],
  ['dividends', 'Dividendes reçus', '$'],
  ['transactions', 'Transactions', '#'],
  ['excess', 'Écart avec SPY passif', '%'],
] as const

const last = computed(() => props.run.days.at(-1))
const initial = computed(() => props.run.manifest.design.initial)
const dates = computed(() =>
  props.run.days.length
    ? [props.run.days[0].day, ...props.run.days.map((d) => d.next_session)]
    : [],
)
const series = computed(() =>
  strategies.map((s) => {
    let peak = initial.value
    const values = props.run.days.map((d) => {
      const v = d.strategies[s].equity
      peak = Math.max(peak, v)
      if (measure.value === 'return') return (v / initial.value - 1) * 100
      if (measure.value === 'drawdown') return (v / peak - 1) * 100
      if (measure.value === 'exposure') return d.strategies[s].exposure * 100
      return v
    })
    return { name: names[s], values: [measure.value === 'equity' ? initial.value : 0, ...values] }
  }),
)

function fmt(v: number | null | undefined, unit: string) {
  if (unit === '%') return percent(v)
  if (unit === '$') return money(v)
  return number(v, unit === '#' ? 0 : 2)
}
</script>

<template>
  <div v-if="last" class="cards">
    <article v-for="s in strategies" :key="s" :style="{ '--strategy': colors[s] }">
      <h3>{{ names[s] }}</h3>
      <strong>{{ money(last.strategies[s].equity) }}</strong>
      <div :class="(run.metrics[s].pnl ?? 0) >= 0 ? 'gain' : 'loss'">
        {{ money(run.metrics[s].pnl) }} · {{ percent(run.metrics[s].total_return) }}
      </div>
      <small
        >Exposition {{ percent(last.strategies[s].exposure) }} · Repli max
        {{ percent(run.metrics[s].max_drawdown) }}</small
      >
    </article>
  </div>
  <section class="box">
    <div class="section-head">
      <div>
        <div class="eyebrow">TRAJECTOIRES DES PORTEFEUILLES</div>
        <h2>{{ measures[measure] }}</h2>
      </div>
      <select v-model="measure" aria-label="Mesure du graphique">
        <option v-for="(label, key) in measures" :key="key" :value="key">{{ label }}</option>
      </select>
    </div>
    <Chart
      :dates="dates"
      :series="series"
      :palette="Object.values(colors)"
      :unit="measure === 'equity' ? 'USD' : '%'"
      label="Quatre portefeuilles indépendants"
    />
  </section>
  <section class="box">
    <h2>Performances comparées</h2>
    <Plot :option="bars" label="Performances comparées des quatre stratégies" />
    <p>
      Comparez les stratégies au sein de chaque groupe : le ratio de Sharpe est sans unité, les
      trois autres mesures sont en pourcentage. Une mesure indisponible n’a pas de barre.
    </p>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>Mesure</th>
            <th v-for="s in strategies" :key="s">{{ names[s] }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="[key, label, unit] in financial" :key="key">
            <th>{{ label }}</th>
            <td v-for="s in strategies" :key="s">{{ fmt(run.metrics[s][key], unit) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <small
      >La volatilité et le ratio de Sharpe demandent 20 rendements ; le Sharpe suppose un taux sans
      risque nul. Les dividendes sont versés en espèces à la date de détachement.</small
    >
  </section>
  <section class="box">
    <h2>Effet de la spécialisation</h2>
    <div class="impact">
      <p v-for="s in ['original', 'teacher', 'passive'] as const" :key="s">
        face à {{ names[s] }}
        <b
          >{{
            number(
              100 *
                ((run.metrics.specialized.total_return ?? 0) - (run.metrics[s].total_return ?? 0)),
            )
          }}
          pts</b
        >
      </p>
    </div>
  </section>
</template>
