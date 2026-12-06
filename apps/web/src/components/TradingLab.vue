<script setup lang="ts">
import ModelComparison from "./ModelComparison.vue"
import { computed, onMounted, onBeforeUnmount, reactive, ref, watch } from 'vue'
import {
  research,
  usd,
  pct,
  type Config,
  type Run,
  type RunInfo,
} from '../research'
import ResearchChart from './ResearchChart.vue'
const panel = ref<'portfolio' | 'models'>('portfolio')
const config = reactive<Config>({
  kind: 'fixture',
  variant: null,
  mode: 'historical',
  start: '2025-06-02',
  end: '2025-06-13',
  initial: 10000,
  fee_bps: 5,
  slip_bps: 2,
})
const history = ref<RunInfo[]>([]),
  id = ref(''),
  run = ref<Run>(),
  error = ref(''),
  busy = ref(false),
  selected = ref(0),
  reveal = ref(false),
  playing = ref(false),
  speed = ref(1000)
let poll: ReturnType<typeof setTimeout>,
  alive = true
const entries = computed(() => Object.entries(run.value?.journal ?? {}))
const entry = computed(() => entries.value[selected.value]?.[1])
const rows = computed(() =>
  entries.value.flatMap(([, e]) => (e.outcome ? [e.outcome] : [])),
)
const latest = computed(() => rows.value.at(-1))
const status: Record<string, string> = {
  running: 'En cours',
  completed: 'Terminée',
  failed: 'En échec',
  paused: 'En pause',
  cancelled: 'Annulée',
}
watch(
  () => config.kind,
  (k) => {
    if (k === 'fixture') {
      config.variant = null
      config.mode = 'historical'
      config.start = '2025-06-02'
      config.end = '2025-06-13'
    } else {
      config.start = '2025-06-01'
      config.end = '2026-11-30'
    }
  },
)
async function load() {
  history.value = await research<RunInfo[]>('runs')
  if (!id.value && history.value.length) id.value = history.value[0].id
  const key = id.value
  if (
    key &&
    (!run.value ||
      run.value.id !== key ||
      run.value.status !== history.value.find((r) => r.id === key)?.status ||
      run.value.status === 'running')
  ) {
    const detail = await research<Run>('runs/' + key)
    if (id.value === key) run.value = detail
  }
}
async function refresh() {
  try {
    await load()
  } catch (e) {
    error.value = String(e)
  } finally {
    if (alive) poll = setTimeout(refresh, 3000)
  }
}
onMounted(refresh)
onBeforeUnmount(() => {
  alive = false
  clearTimeout(poll)
  playing.value = false
})
watch(id, () => {
  run.value = undefined
  selected.value = 0
  reveal.value = false
  playing.value = false
  load().catch((e) => (error.value = String(e)))
})
watch(selected, () => (reveal.value = false))
async function command(action: string) {
  busy.value = true
  error.value = ''
  try {
    if (action === 'start') {
      const r = await research<{ id: string }>('runs', 'POST', config)
      id.value = r.id
    } else await research('runs/' + id.value + '/' + action, 'POST')
    await load()
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
async function play() {
  if (playing.value) {
    playing.value = false
    return
  }
  playing.value = true
  const key = id.value
  if (selected.value >= entries.value.length - 1) selected.value = 0
  while (playing.value && alive && key === id.value) {
    reveal.value = true
    await new Promise((r) => setTimeout(r, speed.value))
    if (
      !playing.value ||
      !alive ||
      key !== id.value ||
      selected.value >= entries.value.length - 1
    )
      break
    selected.value++
  }
  playing.value = false
}
</script>
<template>
  <main class="research">
    <header>
      <div>
        <h1>Trading Lab</h1>
        <p>
          Un portefeuille virtuel continu face à un investissement passif dans
          SPY.
        </p>
      </div>
      <label v-if="panel === 'portfolio'"
        >Expériences enregistrées<select v-model="id">
          <option v-if="!history.length" value="">Aucune expérience</option>
          <option v-for="r in history" :key="r.id" :value="r.id">
            {{ r.config.kind === 'fixture' ? 'Fixture' : 'SPY' }} ·
            {{ r.config.start }} · {{ r.id.slice(0, 6) }} ·
            {{ status[r.status] }}
          </option>
        </select></label
      >
    </header>
    <nav class="lab-views" aria-label="Vue du laboratoire">
      <button :aria-pressed="panel==='portfolio'" @click="panel='portfolio'">Portefeuille</button>
      <button :aria-pressed="panel==='models'" @click="panel='models'">Comparaison Qwen</button>
    </nav>
    <ModelComparison v-if="panel==='models'" lab />
    <template v-else>
    <details :open="!history.length">
      <summary>Configurer une expérience</summary>
      <form class="filters" @submit.prevent="command('start')">
        <label
          >Données<select v-model="config.kind">
            <option value="fixture">Fixture pédagogique · données simulées</option>
            <option value="archive">Archive SPY</option>
          </select></label
        >
        <label v-if="config.kind === 'archive'">Modèle
          <select v-model="config.variant">
            <option :value="null">Ollama configuré</option>
            <option value="original">Qwen original · Transformers</option>
            <option value="specialized">Qwen spécialisé · adaptateur local</option>
          </select>
        </label>
        <label
          >Mode<select v-model="config.mode">
            <option value="historical">Replay historique</option>
            <option v-if="config.kind === 'archive'" value="forward">
              Test prospectif
            </option>
          </select></label
        >
        <label>Début<input type="date" required v-model="config.start" /></label
        ><label>Fin<input type="date" required v-model="config.end" /></label>
        <details class="cost-settings"><summary>Capital et frais</summary><div class="filters">
        <label
          >Capital (USD)<input
            type="number"
            min="1"
            required
            v-model.number="config.initial" /></label
        ><label
          >Frais (pb)<input
            type="number"
            min="0"
            max="100"
            step="any"
            v-model.number="config.fee_bps" /></label
        ><label
          >Glissement (pb)<input
            type="number"
            min="0"
            max="100"
            step="any"
            v-model.number="config.slip_bps"
        /></label>
        </div></details>
        <button :disabled="busy" class="primary">Démarrer</button>
      </form>
    </details>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="run"
      ><div class="runbar">
        <strong>{{ status[run.status] }}</strong
        ><span
          >{{ run.metrics.sessions }} / {{ run.total }} séances évaluées</span
        ><progress :max="run.total" :value="run.metrics.sessions" />
        <button
          v-if="run.status === 'running'"
          :disabled="busy"
          @click="command('pause')"
        >
          Pause</button
        ><button
          v-if="['paused', 'failed'].includes(run.status)"
          :disabled="busy"
          @click="command('resume')"
        >
          Reprendre</button
        ><button
          v-if="['paused', 'failed', 'running'].includes(run.status)"
          :disabled="busy"
          @click="command('cancel')"
        >
          Annuler</button
        ><a
          :href="'/api/research/runs/' + id"
          :download="'marketgpt-' + id + '.json'"
          >Exporter JSON</a
        >
      </div>
      <p class="notice" v-if="run.config.kind === 'fixture'">
        Fixture · prix synthétiques et décisions déterministes. Cette exécution
        teste le logiciel.
      </p>
      <p v-else class="notice">{{ run.manifest.source }}</p>
      <p v-if="run.error" role="alert">{{ run.error }}</p>
      <details v-if="run.failures?.length">
        <summary>Historique des échecs ({{ run.failures.length }})</summary>
        <p v-for="failure in run.failures" :key="failure.recorded">
          {{ failure.recorded }} · {{ failure.message }}
        </p>
      </details>
      <div class="kpis">
        <div>
          <small>Valeur du portefeuille</small
          ><strong>{{ usd(run.metrics.final) }}</strong
          ><small>Capital initial {{ usd(run.config.initial) }}</small>
        </div>
        <div>
          <small>Rendement du portefeuille</small
          ><strong>{{ pct(run.metrics.total_return) }}</strong>
        </div>
        <div>
          <small>Rendement de SPY passif</small
          ><strong>{{ pct(run.metrics.benchmark_return) }}</strong>
        </div>
        <div>
          <small>Écart avec SPY</small
          ><strong>{{ pct(run.metrics.excess) }}</strong>
        </div>
      </div>
      <section>
        <h2>Évolution du capital</h2>
        <ResearchChart
          :dates="[
            entries[0]?.[0] ?? run.config.start,
            ...rows.map((r) => r.session),
          ]"
          :series="[
            {
              name: 'Portefeuille',
              values: [run.config.initial, ...rows.map((r) => r.equity)],
            },
            {
              name: 'SPY passif',
              values: [run.config.initial, ...rows.map((r) => r.benchmark)],
            },
          ]"
          :markers="rows.flatMap((r, i) => (r.fill ? [i + 1] : []))"
          label="Comparaison du portefeuille et du benchmark sur les mêmes séances"
        />
        <div class="runbar">
          <span
            >Liquidités
            <b>{{ usd(latest?.account.cash ?? run.config.initial) }}</b></span
          ><span
            >Exposition <b>{{ pct(latest?.exposure ?? 0) }}</b></span
          ><span
            >Repli maximal <b>{{ pct(run.metrics.max_drawdown) }}</b></span
          ><span
            >Sharpe <b>{{ run.metrics.sharpe?.toFixed(2) ?? '—' }}</b></span
          >
        </div>
      </section>
      <section v-if="entry">
        <div class="runbar">
          <h2>Journal des décisions</h2>
          <select aria-label="Séance à inspecter" v-model.number="selected">
            <option v-for="([day], i) in entries" :key="day" :value="i">
              {{ day }}
            </option></select
          ><button @click="play">
            {{ playing ? 'Arrêter' : 'Lire le journal' }}</button
          ><select aria-label="Vitesse de lecture" v-model.number="speed">
            <option :value="2000">0,5×</option>
            <option :value="1000">1×</option>
            <option :value="500">2×</option>
          </select>
        </div>
        <div class="split">
          <div>
            <h3>Informations disponibles</h3>
            <p>
              {{ entry.decision.snapshot.cutoff }} ·
              {{ entry.decision.snapshot.history.length }} cours ·
              {{ entry.decision.snapshot.news.length }} articles
            </p>
            <p>
              Exposition avant décision
              {{ pct(entry.decision.snapshot.exposure) }} · Liquidités
              {{ usd(entry.decision.snapshot.portfolio.cash) }}
            </p>
            <details>
              <summary>Inspecter les entrées exactes</summary>
              <pre>{{ JSON.stringify(entry.decision.snapshot, null, 2) }}</pre>
            </details>
          </div>
          <div>
            <h3>Prévision et décision</h3>
            <p>
              Direction attendue
              <b>{{ entry.decision.allocation.direction }}</b> · Cible
              <b>{{ pct(entry.decision.allocation.target) }}</b> ·
              {{ entry.decision.allocation.action.toUpperCase() }}
            </p>
            <p>{{ entry.decision.allocation.justification }}</p>
            <small>{{ run.manifest.engine.model ?? run.manifest.engine.base }} {{ run.manifest.engine.variant }}</small>
          </div>
        </div>
        <button @click="reveal = !reveal" v-if="entry.outcome">
          {{ reveal ? 'Masquer' : 'Révéler' }} le résultat observé
        </button>
        <p v-else>Décision enregistrée en attente du résultat.</p>
        <div v-if="reveal && entry.outcome">
          <h3>Séance du {{ entry.outcome.session }}</h3>
          <p>
            Ouverture {{ usd(entry.outcome.open) }} → clôture
            {{ usd(entry.outcome.close) }} · Portefeuille
            {{ usd(entry.outcome.equity) }} · Exposition
            {{ pct(entry.outcome.exposure) }}
          </p>
          <p v-if="entry.outcome.fill">
            Exécution {{ usd(entry.outcome.fill.price) }} ·
            {{ entry.outcome.fill.quantity.toFixed(4) }} parts · frais
            {{ usd(entry.outcome.fill.fee) }}
          </p>
          <p v-else>Quantité conservée.</p>
        </div>
      </section>
      <details>
        <summary>Paramètres, provenance et métriques</summary>
        <pre>{{
          JSON.stringify(
            {
              manifest: run.manifest,
              configuration: run.config,
              metrics: run.metrics,
            },
            null,
            2,
          )
        }}</pre>
      </details></template
    >
    <p v-else-if="!history.length">
      Démarrez la démonstration pour suivre un portefeuille virtuel de SPY sur neuf séances.
    </p>
    </template>
  </main>
</template>
