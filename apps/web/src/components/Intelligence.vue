<script setup lang="ts">
import ModelComparison from './ModelComparison.vue'
import { computed, ref, watch } from 'vue'
import { research, usd, pct, type Snapshot } from '../research'
import ResearchChart from './ResearchChart.vue'
import {
  candle,
  movingAverage,
  rsi,
  rollingVolatility,
  finite,
  type ChartSeries,
} from '../visualization/data'
const day = ref(
    new URLSearchParams(location.hash.split('?')[1]).get('day') ??
      new Date().toISOString().slice(0, 10),
  ),
  source = ref('team'),
  snapshot = ref<Snapshot>(),
  error = ref(''),
  busy = ref(false)
const synthesis = ref(''),
  generating = ref(false)
async function summarize() {
  const token = sequence
  generating.value = true
  try {
    const r = await research<{ text: string; model: string }>(
      'synthesis?day=' + day.value + '&source=' + source.value,
      'POST',
    )
    if (token === sequence) synthesis.value = r.model + ' · ' + r.text
  } catch (e) {
    if (token === sequence) synthesis.value = String(e)
  } finally {
    generating.value = false
  }
}
let sequence = 0
watch(
  [day, source],
  async () => {
    synthesis.value = ''
    const token = ++sequence
    busy.value = true
    error.value = ''
    snapshot.value = undefined
    try {
      const data = await research<Snapshot>(
        'intelligence?day=' + day.value + '&source=' + source.value,
      )
      if (token === sequence) snapshot.value = data
    } catch (e) {
      if (token === sequence) error.value = String(e)
    } finally {
      if (token === sequence) busy.value = false
    }
  },
  { immediate: true },
)
const prices = computed(() => snapshot.value?.history ?? [])
const latest = computed(() => prices.value.at(-1))
const change = computed(() =>
  prices.value.length > 1 ? latest.value!.close / prices.value.at(-2)!.close - 1 : null,
)
const trend = computed(() =>
  prices.value.length < 2
    ? 'Indisponible'
    : latest.value!.close > prices.value[0].close
      ? 'En hausse'
      : latest.value!.close < prices.value[0].close
        ? 'En baisse'
        : 'Stable',
)
const sentiment = computed(() => {
  const items =
    snapshot.value?.news.flatMap((n) => (typeof n.sentiment === 'number' ? [n.sentiment] : [])) ??
    []
  return items.length ? (items.reduce((a, b) => a + b) / items.length).toFixed(2) : 'Indisponible'
})
const forecasts = computed(() => snapshot.value?.predictions ?? [])
const chartDates = computed(() => [
  ...prices.value.map((p) => p.session),
  ...(forecasts.value.length ? ['Prochaine clôture'] : []),
])
const candles = computed(() => prices.value.map(candle))
const hasOhlc = computed(() => candles.value.length > 0 && candles.value.every((v) => v !== null))
const indicatorOverlay = ref(false)
const closes = computed(() => prices.value.map((p) => p.close))
const padding = (values: (number | null)[]) => (forecasts.value.length ? [...values, null] : values)
const chartSeries = computed<ChartSeries[]>(() => [
  {
    name: 'Clôture observée',
    values: padding(closes.value),
    kind: hasOhlc.value ? 'candle' : 'line',
    candles: hasOhlc.value
      ? [...candles.value, ...(forecasts.value.length ? [null] : [])]
      : undefined,
  },
  ...(indicatorOverlay.value
    ? [20, 50].map((n) => ({
        name: 'MM ' + n,
        values: padding(movingAverage(closes.value, n)),
      }))
    : []),
  ...forecasts.value.map((p) => ({
    name: p.family + ' · prévision',
    kind: 'point' as const,
    values: [...closes.value.map(() => null), p.predicted_close_usd],
  })),
])
const volume = computed(() =>
  padding(prices.value.map((p) => finite((p as { volume?: unknown }).volume))),
)
const rsiSeries = computed<ChartSeries[]>(() => [
  { name: 'RSI 14', color: '#A78BFA', values: padding(rsi(closes.value)) },
])
const volSeries = computed<ChartSeries[]>(() => [
  { name: 'Volatilité 20 séances annualisée', values: padding(rollingVolatility(closes.value)) },
])
const sentimentSeries = computed<ChartSeries[]>(() => [
  {
    name: 'Sentiment des articles disponibles',
    kind: 'bar',
    values: (snapshot.value?.news ?? []).map((n) => finite(n.sentiment)),
  },
])
const agreement = computed(() => {
  if (forecasts.value.length !== 2 || !latest.value) return ''
  const directions = forecasts.value.map((p) =>
    Math.sign(p.predicted_close_usd - latest.value!.close),
  )
  return directions[0] === directions[1]
    ? 'Les deux modèles anticipent la même direction.'
    : 'Les modèles divergent sur la direction.'
})
</script>
<template>
  <main class="research">
    <header>
      <div>
        <h1>Market Intelligence</h1>
        <p>Les informations disponibles sur SPY à la date choisie.</p>
      </div>
      <div class="filters">
        <label
          >Source<select v-model="source">
            <option value="team">Modules de l’équipe</option>
            <option value="archive">Archive horodatée</option>
          </select></label
        ><label>Observation<input v-model="day" type="date" /></label>
      </div>
    </header>

    <p v-if="busy" role="status">Chargement des observations…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="snapshot"
      ><p v-for="issue in snapshot.issues" :key="issue" role="alert">
        {{ issue }}
      </p>
      <div class="kpis">
        <div>
          <small>Dernière clôture · SPY</small
          ><strong>{{ latest ? usd(latest.close) : 'Indisponible' }}</strong
          ><small>{{ latest?.session }}</small>
        </div>
        <div>
          <small>Variation sur une séance</small
          ><strong>{{ change === null ? '—' : pct(change) }}</strong>
        </div>
        <div>
          <small>Tendance sur la fenêtre</small><strong>{{ trend }}</strong>
        </div>
        <div>
          <small>Sentiment moyen · −1 à +1</small><strong>{{ sentiment }}</strong>
        </div>
      </div>
      <section>
        <h2>Prix observé</h2>
        <p>
          {{ hasOhlc ? 'OHLC observé' : 'Clôtures uniquement : OHLC complet non fourni.' }} ·
          {{ snapshot.cutoff }}
        </p>
        <label
          ><input v-model="indicatorOverlay" type="checkbox" /> Moyennes mobiles 20 / 50
          séances</label
        >
        <ResearchChart
          v-if="prices.length"
          :dates="chartDates"
          :series="chartSeries"
          label="Cours de SPY et prévisions ponctuelles distinctes"
          group="market-intelligence"
          :cutoff="latest?.session"
        />
        <p v-else>Aucun prix disponible.</p>
        <template v-if="prices.length">
          <ResearchChart
            v-if="volume.some((v) => v !== null)"
            :dates="chartDates"
            :series="[{ name: 'Volume', kind: 'bar', values: volume }]"
            unit="parts"
            group="market-intelligence"
            compact
            label="Volume observé"
          />
          <ResearchChart
            :dates="chartDates"
            :series="rsiSeries"
            unit=""
            :bounds="[0, 100]"
            group="market-intelligence"
            compact
            label="RSI 14 calculé sur les clôtures disponibles"
          />
          <ResearchChart
            :dates="chartDates"
            :series="volSeries"
            unit="%"
            group="market-intelligence"
            compact
            label="Volatilité annualisée sur 20 rendements"
          />
        </template>
      </section>
      <div class="split">
        <section>
          <h2>Actualités disponibles</h2>
          <ResearchChart
            v-if="sentimentSeries[0].values.some((v) => v !== null)"
            :dates="snapshot.news.map((n, i) => i + 1 + ' · ' + n.published_at.slice(0, 10))"
            :series="sentimentSeries"
            unit=""
            :bounds="[-1, 1]"
            :baseline="0"
            compact
            label="Sentiment par article disponible"
          />
          <article v-for="n in snapshot.news" :key="n.headline + n.published_at">
            <small>{{ n.source }} · {{ n.published_at }}</small>
            <h3>
              <a
                v-if="n.url && /^https?:\/\//i.test(n.url)"
                :href="n.url"
                target="_blank"
                rel="noopener noreferrer"
                >{{ n.headline }}</a><template v-else>{{ n.headline }}</template>
            </h3>
            <p>{{ n.summary }}</p>
            <small>Sentiment {{ n.sentiment ?? '—' }} · Pertinence {{ n.relevance ?? '—' }}</small>
          </article>
          <p v-if="!snapshot.news.length">Aucun article disponible.</p>
        </section>
        <section>
          <h2>Signaux des modèles</h2>
          <p v-for="p in snapshot.predictions" :key="p.family">
            <b>{{ p.family }} · {{ p.version }}</b> · prochaine clôture
            {{ usd(p.predicted_close_usd) }}
          </p>
          <p v-if="!snapshot.predictions.length">
            MLP et Transformer · aucune prévision hors échantillon vérifiée.
          </p>
          <p v-if="agreement">{{ agreement }}</p>
          <h3>Synthèse du LLM</h3>
          <p v-if="synthesis" aria-live="polite">{{ synthesis }}</p>
          <button :disabled="generating || !prices.length" @click="summarize">
            {{ generating ? 'Génération…' : 'Générer une interprétation' }}
          </button>
        </section>
      </div>
      <details>
        <summary>Indicateurs et provenance</summary>
        <p>{{ snapshot.source }} · {{ snapshot.version }} · {{ snapshot.cutoff }}</p>
        <dl v-if="snapshot.indicators">
          <template v-for="(v, k) in snapshot.indicators" :key="k"
            ><dt>{{ k }}</dt>
            <dd>{{ Number(v).toFixed(3) }}</dd></template
          >
        </dl>
      </details></template
    >
    <ModelComparison :day="day" />
  </main>
</template>
