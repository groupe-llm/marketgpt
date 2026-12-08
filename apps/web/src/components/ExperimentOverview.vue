<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { colors, money, names, number, percent, strategies, type Report } from '../experiment'
import { metricBarsOption } from '../plots'

import { rollingVolatility, type ChartSeries } from '../visualization/data'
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
const presentation = ref(false)
const group = computed(() => 'portfolio-' + props.run.id)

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
const makeSeries = (metric: Measure) =>
  strategies.map((s) => {
    let peak = initial.value
    const values = props.run.days.map((d) => {
      const v = d.strategies[s].equity
      peak = Math.max(peak, v)
      if (metric === 'return') return (v / initial.value - 1) * 100
      if (metric === 'drawdown') return (v / peak - 1) * 100
      if (metric === 'exposure') return d.strategies[s].exposure * 100
      return v
    })
    return {
      name: names[s],
      color: colors[s],
      values: [metric === 'equity' ? initial.value : 0, ...values],
      markers:
        metric === 'equity' || metric === 'return'
          ? props.run.days.flatMap((d, i) => (d.strategies[s].fill ? [i + 1] : []))
          : [],
    }
  })
const series = computed(() => makeSeries(measure.value))
const drawdown = computed(() => makeSeries('drawdown'))
const exposure = computed(() => makeSeries('exposure'))
const excess = computed(() =>
  strategies
    .filter((s) => s !== 'passive')
    .map((s) => ({
      name: names[s],
      color: colors[s],
      values: [
        0,
        ...props.run.days.map(
          (d) => (100 * (d.strategies[s].equity - d.strategies.passive.equity)) / initial.value,
        ),
      ],
    })),
)
const pnl = computed(() =>
  strategies.map((s) => ({
    name: names[s],
    color: colors[s],
    kind: 'bar' as const,
    values: props.run.days.map((d) => d.strategies[s].pnl),
  })),
)
const costs = computed(() =>
  strategies.map((s) => {
    let total = 0
    return {
      name: names[s],
      color: colors[s],
      values: [
        0,
        ...props.run.days.map((d) => {
          const fill = d.strategies[s].fill
          total += (fill?.fee ?? 0) + (fill?.slippage ?? 0)
          return total
        }),
      ],
    }
  }),
)

const strategy = ref<(typeof strategies)[number]>('specialized')
const target = computed<ChartSeries[]>(() => [
  {
    name: 'Cible à la décision',
    kind: 'step',
    color: '#D39A38',
    values: props.run.days.map((d) => d.strategies[strategy.value].allocation.target * 100),
  },
  {
    name: 'Exposition avant décision',
    color: colors[strategy.value],
    values: props.run.days.map((d) => d.strategies[strategy.value].previous_exposure * 100),
  },
])
const rolling = computed<ChartSeries[]>(() =>
  strategies.map((s) => ({
    name: names[s],
    color: colors[s],
    values: rollingVolatility([
      initial.value,
      ...props.run.days.map((d) => d.strategies[s].equity),
    ]),
  })),
)
const months = computed(() => [...new Set(props.run.days.map((d) => d.next_session.slice(0, 7)))])
const monthly = computed(() =>
  strategies.map((s) => ({
    strategy: s,
    cells: months.value.map((month) => {
      const start = props.run.days.findIndex((d) => d.next_session.startsWith(month))
      const days = props.run.days.filter((d) => d.next_session.startsWith(month))
      const baseline = start === 0 ? initial.value : props.run.days[start - 1].strategies[s].equity
      const end = days.at(-1)?.strategies[s].equity
      return end === undefined || !baseline ? null : end / baseline - 1
    }),
  })),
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
      <button type="button" :aria-pressed="presentation" @click="presentation = !presentation">
        {{ presentation ? 'Mode recherche' : 'Mode présentation' }}
      </button>
      <select v-model="measure" aria-label="Mesure du graphique">
        <option v-for="(label, key) in measures" :key="key" :value="key">{{ label }}</option>
      </select>
    </div>
    <Chart
      :dates="dates"
      :series="series"
      :palette="Object.values(colors)"
      :unit="measure === 'equity' ? 'USD' : '%'"
      :group="group"
      :presentation="presentation"
      :baseline="measure === 'equity' ? undefined : 0"
      :bounds="measure === 'exposure' ? [0, 100] : undefined"
      label="Quatre portefeuilles indépendants"
    />
  </section>
  <section v-if="measure !== 'drawdown'" class="box">
    <h2>Repli depuis le sommet</h2>
    <Chart
      :dates="dates"
      :series="drawdown"
      unit="%"
      :baseline="0"
      :group="group"
      compact
      :presentation="presentation"
      label="Drawdown des quatre portefeuilles"
    />
  </section>
  <section v-if="measure !== 'exposure'" class="box">
    <h2>Exposition réalisée à la clôture</h2>
    <Chart
      :dates="dates"
      :series="exposure"
      unit="%"
      :bounds="[0, 100]"
      :group="group"
      compact
      :presentation="presentation"
      label="Exposition réalisée"
    />
  </section>
  <details v-if="!presentation" class="box">
    <summary>Analyses complémentaires</summary>
    <h2>Écart de rendement cumulé avec SPY passif</h2>
    <Chart
      :dates="dates"
      :series="excess"
      unit="pts"
      :baseline="0"
      label="Écart en points de pourcentage"
    />
    <h2>Gain ou perte par séance</h2>
    <Chart :dates="dates.slice(1)" :series="pnl" :baseline="0" label="PnL par séance" />
    <h2>Coûts d'exécution cumulés</h2>
    <Chart :dates="dates" :series="costs" :baseline="0" label="Coûts cumulés" />
    <h2>Volatilité annualisée glissante · 20 rendements</h2>
    <Chart
      :dates="dates"
      :series="rolling"
      unit="%"
      label="Volatilité glissante des portefeuilles"
    />
    <h2>Exposition avant décision et cible demandée</h2>
    <select v-model="strategy" aria-label="Stratégie à examiner">
      <option v-for="s in strategies" :key="s" :value="s">{{ names[s] }}</option>
    </select>
    <Chart
      :dates="run.days.map((d) => d.day)"
      :series="target"
      unit="%"
      :bounds="[0, 100]"
      label="Exposition à la date de décision"
    />
    <h2>Rendements mensuels observés</h2>
    <small
      >Les premier et dernier mois peuvent être partiels. Rendements composés à partir des valeurs
      de compte enregistrées.</small
    >
    <div class="scroll">
      <table>
        <caption>
          Rendements sur les séances disponibles uniquement
        </caption>
        <thead>
          <tr>
            <th>Stratégie</th>
            <th v-for="month in months" :key="month">{{ month }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in monthly" :key="row.strategy">
            <th>{{ names[row.strategy] }}</th>
            <td
              v-for="(v, i) in row.cells"
              :key="i"
              :style="{
                backgroundColor:
                  v === null
                    ? 'transparent'
                    : v >= 0
                      ? 'rgba(22,160,133,' + Math.min(0.5, Math.abs(v) * 5) + ')'
                      : 'rgba(214,92,103,' + Math.min(0.5, Math.abs(v) * 5) + ')',
              }"
            >
              {{ percent(v) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </details>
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
              run.metrics.specialized.total_return == null || run.metrics[s].total_return == null
                ? null
                : 100 * (run.metrics.specialized.total_return - run.metrics[s].total_return),
            )
          }}
          pts</b
        >
      </p>
    </div>
  </section>
</template>
