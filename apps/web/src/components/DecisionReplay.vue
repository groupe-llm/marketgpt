<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  strategies,
  names,
  colors,
  money,
  number,
  percent,
  pretty,
  actions,
  type Report,
} from '../experiment'
import { candle, type ChartSeries } from '../visualization/data'
const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ run: Report }>()
const index = ref(0),
  reveal = ref(false),
  playing = ref(false),
  speed = ref(1800)
const d = computed(() => props.run.days[index.value])
const chartDates = computed(() =>
  d.value
    ? [...d.value.history.map((b) => b.session), ...(reveal.value ? [d.value.next_session] : [])]
    : [],
)
const priceSeries = computed<ChartSeries[]>(() => {
  const row = d.value
  if (!row) return []
  const history = row.history
  const values = history.map((b) => b.close)
  const candles = history.map(candle)
  const hasOhlc = candles.length > 0 && candles.every((c) => c !== null)
  return [
    {
      name: 'SPY · historique',
      values: [...values, ...(reveal.value ? [null] : [])],
      kind: hasOhlc ? 'candle' : 'line',
      candles: hasOhlc ? [...candles, ...(reveal.value ? [null] : [])] : undefined,
    },
    ...(reveal.value
      ? [
          {
            name: 'Clôture suivante',
            kind: 'point' as const,
            color: '#A78BFA',
            values: [...values.map(() => null), row.close],
          },
          {
            name: 'Ouverture suivante',
            kind: 'point' as const,
            color: '#D39A38',
            values: [...values.map(() => null), row.open],
          },
          ...strategies
            .filter((s) => row.strategies[s].fill)
            .map((s) => ({
              name: names[s] + ' · exécution',
              color: colors[s],
              kind: 'point' as const,
              values: [...values.map(() => null), row.strategies[s].fill!.price],
            })),
        ]
      : []),
  ]
})
const allocationSeries = computed<ChartSeries[]>(() =>
  d.value
    ? [
        {
          name: 'Exposition avant',
          kind: 'bar',
          color: '#9299A5',
          values: strategies.map((s) => d.value!.strategies[s].previous_exposure * 100),
        },
        {
          name: 'Exposition cible',
          kind: 'bar',
          color: '#5285DF',
          values: strategies.map((s) => d.value!.strategies[s].allocation.target * 100),
        },
      ]
    : [],
)
const outcomeSeries = computed<ChartSeries[]>(() =>
  d.value && reveal.value
    ? strategies.map((s) => ({
        name: names[s],
        kind: 'bar',
        color: colors[s],
        values: strategies.map((k) => (k === s ? d.value!.strategies[s].pnl : null)),
      }))
    : [],
)
let timer: ReturnType<typeof setTimeout>
function step(delta: number) {
  playing.value = false
  index.value = Math.max(0, Math.min(props.run.days.length - 1, index.value + delta))
}
function key(e: KeyboardEvent) {
  if ((e.target as HTMLElement).matches('input,select,textarea,button')) return
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
    e.preventDefault()
    step(e.key === 'ArrowRight' ? 1 : -1)
  }
}
function tick() {
  clearTimeout(timer)
  if (!playing.value) return
  timer = setTimeout(() => {
    if (!reveal.value) reveal.value = true
    else if (index.value < props.run.days.length - 1) index.value++
    else playing.value = false
    tick()
  }, speed.value)
}
watch([playing, speed], tick)
watch(index, () => (reveal.value = false), { flush: 'sync' })
onMounted(() => window.addEventListener('keydown', key))
onBeforeUnmount(() => {
  clearTimeout(timer)
  window.removeEventListener('keydown', key)
})
</script>
<template>
  <div v-if="d" class="replay">
    <section class="box timeline">
      <div class="section-head">
        <div>
          <div class="eyebrow">REJOUER LES DÉCISIONS</div>
          <h2>{{ d.day }}</h2>
        </div>
        <span>Séance {{ index + 1 }} / {{ run.days.length }}</span>
      </div>
      <input
        v-model.number="index"
        aria-label="Séance historique"
        type="range"
        min="0"
        :max="run.days.length - 1"
        @input="playing = false"
      />
      <div class="commands">
        <button aria-label="Séance précédente" :disabled="index === 0" @click="step(-1)">
          ← Précédente</button
        ><button @click="playing = !playing">
          {{ playing ? 'Pause' : 'Lecture' }}</button
        ><button :disabled="index === run.days.length - 1" @click="step(1)">Suivante →</button
        ><select v-model="speed" aria-label="Vitesse de lecture">
          <option :value="3600">0.5×</option>
          <option :value="1800">1×</option>
          <option :value="900">2×</option></select
        ><select v-model="index" aria-label="Date de décision" @change="playing = false">
          <option v-for="(r, i) in run.days" :key="r.day" :value="i">
            {{ r.day }}
          </option>
        </select>
      </div>
    </section>
    <section class="box">
      <div class="eyebrow">01 / CONTEXTE DE MARCHÉ</div>
      <div class="section-head">
        <h2>SPY au moment de la décision</h2>
        <strong>{{ money(d.history.at(-1)?.close) }}</strong>
      </div>
      <small>{{ d.cutoff }} · {{ run.manifest.source }}</small>
      <div class="impact">
        <p>
          Rendement récent <b>{{ percent(Number(d.signals.price_return)) }}</b>
        </p>
        <p>
          Volatilité journalière
          <b>{{ percent(Number(d.signals.daily_volatility)) }}</b>
        </p>
        <p>
          Ouverture à clôture
          <b>{{ percent(Number(d.signals.last_open_to_close)) }}</b>
        </p>
      </div>
      <Chart
        :key="d.day"
        :dates="chartDates"
        :series="priceSeries"
        :cutoff="d.history.at(-1)?.session"
        label="SPY au cutoff de décision et résultat après révélation"
      />
      <p v-if="!reveal">
        Les cours, exécutions et résultats de la prochaine séance restent masqués.
      </p>
      <details>
        <summary>Historique des cours, signaux admis et horodatage des sources</summary>
        <pre>{{ pretty({ signals: d.signals, sources: d.sources }) }}</pre>
      </details>
    </section>
    <section class="box">
      <div class="eyebrow">02 / DÉCISIONS INDÉPENDANTES</div>
      <h2>Ordres des portefeuilles</h2>
      <Chart
        :dates="strategies.map((s) => names[s])"
        :series="allocationSeries"
        :bounds="[0, 100]"
        unit="%"
        horizontal
        label="Exposition avant décision et exposition cible"
      />
      <div class="cards">
        <article v-for="s in strategies" :key="s" :style="{ '--strategy': colors[s] }">
          <h3>{{ names[s] }}</h3>
          <strong>{{
            actions[d.strategies[s].allocation.action] ?? d.strategies[s].allocation.action
          }}</strong>
          <p v-if="d.strategies[s].fallback" class="issue">Réponse invalide : position conservée</p>
          <div>
            {{ percent(d.strategies[s].previous_exposure) }} →
            {{ percent(d.strategies[s].allocation.target) }}
          </div>
          <p>{{ d.strategies[s].allocation.justification }}</p>
          <details>
            <summary>Examiner la décision</summary>
            <small
              >Liquidités avant décision {{ money(d.strategies[s].before.cash) }} ·
              {{ number(d.strategies[s].before.shares, 4) }} parts</small
            >
            <p v-if="s === 'teacher'">
              {{ run.manifest.teacher }} · Tendance au-delà de ±0,5 % : 75 % ou 25 %, sinon 50 %. Un
              conflit, un retournement ou une volatilité journalière supérieure à 1,5 % plafonne
              l'exposition à 50 %. Aucun ordre sous le rééquilibrage minimal.
            </p>
            <p>{{ d.strategies[s].allocation.evidence?.join(', ') }}</p>
            <p v-for="risk in d.strategies[s].allocation.risks" :key="risk">
              {{ risk }}
            </p>
            <p v-if="d.strategies[s].inference">
              Confiance {{ percent(d.strategies[s].allocation.confidence) }} ·
              {{ number(d.strategies[s].inference?.seconds) }} s de génération
            </p>
          </details>
        </article>
      </div>
    </section>
    <section class="box outcome">
      <div class="eyebrow">03 / SÉANCE SUIVANTE</div>
      <div class="section-head">
        <h2>{{ reveal ? d.next_session : 'Résultat du marché' }}</h2>
        <button class="primary" @click="reveal = !reveal">
          {{ reveal ? 'Masquer le résultat' : 'Révéler le résultat observé' }}
        </button>
      </div>
      <Transition name="reveal"
        ><div v-if="reveal">
          <p>
            Ouverture {{ money(d.open) }} → Clôture {{ money(d.close) }} ·
            {{ percent(d.close / d.open - 1) }}
            <span v-if="d.dividend"> · Dividende détaché {{ money(d.dividend) }} par part</span>
          </p>
          <Chart
            :dates="strategies.map((s) => names[s])"
            :series="outcomeSeries"
            :baseline="0"
            horizontal
            label="Gain ou perte effectivement enregistré pour la séance"
          />
          <div class="scroll">
            <table>
              <thead>
                <tr>
                  <th>Stratégie</th>
                  <th>Parts échangées</th>
                  <th>Prix d'exécution</th>
                  <th>Coûts</th>
                  <th>Gain de la séance</th>
                  <th>Valeur</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in strategies" :key="s">
                  <th>{{ names[s] }}</th>
                  <td>{{ number(d.strategies[s].fill?.quantity ?? 0, 4) }}</td>
                  <td>{{ money(d.strategies[s].fill?.price) }}</td>
                  <td>
                    {{
                      money(
                        (d.strategies[s].fill?.fee ?? 0) + (d.strategies[s].fill?.slippage ?? 0),
                      )
                    }}
                  </td>
                  <td :class="d.strategies[s].pnl >= 0 ? 'gain' : 'loss'">
                    {{ money(d.strategies[s].pnl) }}
                  </td>
                  <td>{{ money(d.strategies[s].equity) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <button :disabled="index === run.days.length - 1" @click="step(1)">
            Passer à la séance suivante →
          </button>
        </div></Transition
      >
    </section>
  </div>
</template>
