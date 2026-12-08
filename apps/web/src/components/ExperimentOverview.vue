<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { colors, money, names, number, percent, strategies, type Report } from '../experiment'

const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ run: Report }>()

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
    return { name: names[s], values: [metric === 'equity' ? initial.value : 0, ...values] }
  })
const series = computed(() => makeSeries(measure.value))
const drawdown = computed(() => makeSeries('drawdown'))
const exposure = computed(() => makeSeries('exposure'))
const excess = computed(() => strategies.filter(s => s !== 'passive').map(s => ({ name: names[s], color: colors[s], values: [0, ...props.run.days.map(d => 100 * (d.strategies[s].equity - d.strategies.passive.equity) / initial.value)] })))
const pnl = computed(() => strategies.map(s => ({ name: names[s], color: colors[s], kind: 'bar' as const, values: props.run.days.map(d => d.strategies[s].pnl) })))
const costs = computed(() => strategies.map(s => { let total = 0; return { name: names[s], color: colors[s], values: [0, ...props.run.days.map(d => { const fill = d.strategies[s].fill; total += (fill?.fee ?? 0) + (fill?.slippage ?? 0); return total })] } }))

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
      <button type="button" :aria-pressed="presentation" @click="presentation = !presentation">{{ presentation ? 'Mode recherche' : 'Mode présentation' }}</button>
      <select v-model="measure" aria-label="Mesure du graphique">
        <option v-for="(label, key) in measures" :key="key" :value="key">{{ label }}</option>
      </select>
    </div>
    <Chart
      :dates="dates"
      :series="series"
      :palette="Object.values(colors)"
      :unit="measure === 'equity' ? 'USD' : '%'"
      :group="group" :presentation="presentation" :baseline="measure === 'equity' ? undefined : 0" :bounds="measure === 'exposure' ? [0, 100] : undefined"
      label="Quatre portefeuilles indépendants"
    />
  </section>
  <section v-if="measure !== 'drawdown'" class="box">
    <h2>Repli depuis le sommet</h2>
    <Chart :dates="dates" :series="drawdown" unit="%" :baseline="0" :group="group" compact :presentation="presentation" label="Drawdown des quatre portefeuilles" />
  </section>
  <section v-if="measure !== 'exposure'" class="box">
    <h2>Exposition réalisée à la clôture</h2>
    <Chart :dates="dates" :series="exposure" unit="%" :bounds="[0, 100]" :group="group" compact :presentation="presentation" label="Exposition réalisée" />
  </section>
  <details v-if="!presentation" class="box">
    <summary>Analyses complémentaires</summary>
    <h2>Écart de rendement cumulé avec SPY passif</h2>
    <Chart :dates="dates" :series="excess" unit="pts" :baseline="0" label="Écart en points de pourcentage" />
    <h2>Gain ou perte par séance</h2>
    <Chart :dates="dates.slice(1)" :series="pnl" :baseline="0" label="PnL par séance" />
    <h2>Coûts d'exécution cumulés</h2>
    <Chart :dates="dates" :series="costs" :baseline="0" label="Coûts cumulés" />
  </details>
  <section class="box">
    <h2>Performances comparées</h2>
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
              run.metrics.specialized.total_return == null || run.metrics[s].total_return == null ? null : 100 * (run.metrics.specialized.total_return - run.metrics[s].total_return),
            )
          }}
          pts</b
        >
      </p>
    </div>
  </section>
</template>
