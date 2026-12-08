<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  codeLabel,
  statuses,
  type Overview,
  type Report,
  type Session,
  type Summary,
} from '../experiment'
import { research } from '../research'
import ExperimentDesign from './ExperimentDesign.vue'
import ExperimentMonitor from './ExperimentMonitor.vue'
import ExperimentOverview from './ExperimentOverview.vue'
import ModelIntelligence from './ModelIntelligence.vue'

const Replay = defineAsyncComponent(() => import('./DecisionReplay.vue'))
const TrainingCurves = defineAsyncComponent(() => import('./TrainingCurves.vue'))
const Legacy = defineAsyncComponent(() => import('./LegacyTradingLab.vue'))

const tabs = {
  overview: "Vue d'ensemble",
  training: 'Entraînement',
  intelligence: 'Qualité des réponses',
  replay: 'Rejouer les décisions',
  experiments: 'Expériences',
} as const
type Tab = keyof typeof tabs

const POLL_MS = 3500
const PAGE = 200

const tab = ref<Tab>('overview'),
  profiles = ref<string[]>(['default']),
  offline = ref(false),
  history = ref<Summary[]>([]),
  id = ref(''),
  overview = ref<Overview>(),
  days = ref<Session[]>([]),
  error = ref(''),
  busy = ref(false),
  legacy = ref(false),
  artifact = ref<HTMLInputElement>()

/** La cohorte affichée : vue d'ensemble interrogée + séances chargées par pages. */
const run = computed<Report | undefined>(() =>
  overview.value ? ({ ...overview.value, days: days.value } as Report) : undefined,
)
const manifest = computed(() => overview.value?.manifest)
const last = computed(() => days.value.at(-1))
const imported = computed(() => id.value.startsWith('import-'))
const routes = (key: string, suffix = '') => 'experiments/' + key + suffix

/** Vue d'ensemble, puis uniquement les séances que l'interface n'a pas encore. */
async function detail() {
  const key = id.value
  if (!key) return
  const next = await research<Overview>(routes(key, '/summary'))
  if (id.value !== key) return
  if (next.checkpoints < days.value.length) days.value = []
  while (days.value.length < next.checkpoints) {
    const after = days.value.at(-1)?.day
    const query = `/days?limit=${PAGE}` + (after ? '&after=' + encodeURIComponent(after) : '')
    const page = await research<Session[]>(routes(key, query))
    if (id.value !== key) return
    if (!page.length) break
    days.value = [...days.value, ...page]
  }
  overview.value = next
}

let polls = 0
async function refresh() {
  history.value = await research<Summary[]>('experiments')
  if (!id.value) {
    if (history.value.length) id.value = history.value[0].id
    return
  }
  const summary = history.value.find((h) => h.id === id.value)
  const current = overview.value
  const changed =
    !current ||
    (summary &&
      (summary.status !== current.status ||
        (summary.detail != null && summary.detail !== current.detail) ||
        (summary.checkpoints != null && summary.checkpoints !== current.checkpoints)))
  // A running cohort is re-read every few polls so worker liveness and timings stay current.
  const active = current && ['queued', 'running'].includes(current.status) && ++polls % 4 === 0
  if (changed || active) await detail()
}

let timer: ReturnType<typeof setTimeout>,
  alive = true
async function poll() {
  try {
    await refresh()
  } catch (e) {
    error.value = String(e)
  } finally {
    if (alive && !offline.value) timer = setTimeout(poll, POLL_MS)
  }
}

onMounted(async () => {
  try {
    const mode = await research<{ offline: boolean; choices: string[] }>('experiments/profiles')
    profiles.value = mode.choices
    offline.value = mode.offline
  } catch (e) {
    error.value = String(e)
  }
  await poll()
})
onBeforeUnmount(() => {
  alive = false
  clearTimeout(timer)
})
watch(id, () => {
  overview.value = undefined
  days.value = []
  detail().catch((e) => (error.value = String(e)))
})

async function command(action: 'pause' | 'resume' | 'cancel') {
  busy.value = true
  error.value = ''
  try {
    await research(routes(id.value, '/' + action), 'POST')
    await detail()
    await refresh()
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}

async function started(key: string) {
  id.value = key
  await refresh().catch((e) => (error.value = String(e)))
}

function design() {
  tab.value = 'experiments'
  legacy.value = false
}

function select(key: string) {
  id.value = key
  tab.value = 'overview'
}

async function loadFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    if (file.size > 110_000_000) throw Error('Le bundle dépasse la taille autorisée')
    const doc = JSON.parse(await file.text())
    id.value = (await research<{ id: string }>('experiments/import', 'POST', doc)).id
    tab.value = 'overview'
    await refresh()
    error.value = ''
  } catch (err) {
    error.value = String(err)
  } finally {
    input.value = ''
  }
}

async function download() {
  try {
    const doc = await research(routes(id.value, '/export'))
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc)], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'marketgpt-' + id.value + '.json'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
  } catch (e) {
    error.value = String(e)
  }
}
</script>

<template>
  <main class="terminal">
    <header class="lab-head">
      <div>
        <div class="eyebrow">MARKETGPT / RECHERCHE</div>
        <h1>Trading Lab</h1>
      </div>
      <div class="commands">
        <select v-if="history.length" v-model="id" aria-label="Expérience affichée">
          <option v-for="h in history" :key="h.id" :value="h.id">{{ h.name }}</option>
        </select>
        <button v-if="offline" @click="artifact?.click()">Importer un bundle</button>
        <button v-else @click="design">Nouvelle expérience</button>
        <button :disabled="run?.status !== 'completed'" @click="download">Exporter</button>
      </div>
      <div class="meta">
        <strong>{{ run ? (statuses[run.status] ?? run.status) : 'Brouillon' }}</strong><span
          >SPY</span
        ><template v-if="manifest"
          ><span>{{ manifest.dates[0] }} → {{ manifest.dates.at(-1) }}</span
          ><span>{{ manifest.dataset_version }}</span
          ><code :title="run?.id">{{ run?.id.slice(0, 12) }}</code
          ><b v-if="imported">{{
            run?.verified === false ? 'Bundle importé · non revérifié' : 'Bundle importé'
          }}</b></template
        >
      </div>
    </header>
    <nav class="lab-nav" aria-label="Onglets du Trading Lab">
      <button
        v-for="(label, key) in tabs"
        :key="key"
        :aria-current="tab === key ? 'page' : undefined"
        @click="tab = key"
      >
        {{ label }}
      </button>
    </nav>
    <p v-if="error" role="alert" class="issue">
      {{ error }} <button @click="error = ''">Fermer</button>
    </p>
    <TrainingCurves
      v-if="tab === 'training' && run"
      :key="id"
      :run="run"
      :history="history.filter((h) => h.id !== id)"
    />
    <section v-else-if="tab !== 'experiments' && !last" class="blank">
      <h2>{{ run ? 'En attente de la première séance' : "Aucun résultat d'expérience" }}</h2>
      <p>
        {{
          run?.detail ??
          'Lancez une comparaison sur la période réservée ou ouvrez un bundle enregistré.'
        }}
      </p>
      <button @click="tab = 'experiments'">Ouvrir les expériences</button>
      <button @click="artifact?.click()">Importer un bundle</button>
    </section>
    <ExperimentOverview v-else-if="tab === 'overview' && run" :run="run" />
    <ModelIntelligence v-else-if="tab === 'intelligence' && run" :key="id" :run="run" />
    <Replay v-else-if="tab === 'replay' && run" :key="id" :run="run" />
    <template v-else-if="tab === 'experiments'">
      <ExperimentDesign
        v-if="!offline"
        :profiles="profiles"
        @started="started"
        @import="artifact?.click()"
      />
      <ExperimentMonitor
        :id="id"
        :run="run"
        :history="history"
        :busy="busy"
        @command="command"
        @select="select"
        @inspect="tab = 'overview'"
      />
      <details
        v-if="!offline"
        class="box"
        @toggle="legacy = ($event.target as HTMLDetailsElement).open"
      >
        <summary>Replays Ollama et portefeuilles prospectifs</summary>
        <Legacy v-if="legacy" />
      </details>
    </template>
    <details v-if="manifest" class="box">
      <summary>Provenance et limites scientifiques</summary>
      <p>{{ manifest.source }} · {{ manifest.teacher }}</p>
      <code>{{ manifest.dataset }}<br />{{ codeLabel(manifest.code) }}</code>
      <p v-for="l in manifest.limitations" :key="l">{{ l }}</p>
    </details>
    <input ref="artifact" hidden type="file" accept=".json,application/json" @change="loadFile" />
  </main>
</template>

<style src="../terminal.css"></style>
