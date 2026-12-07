<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  onMounted,
  onBeforeUnmount,
  reactive,
  ref,
  watch,
} from 'vue'
import { research } from '../research'
import {
  strategies,
  variants,
  names,
  colors,
  number,
  percent,
  money,
  pretty,
  type Summary,
  type Report,
  type Manifest,
  type Design,
} from '../experiment'
const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const Replay = defineAsyncComponent(() => import('./DecisionReplay.vue'))
const Legacy = defineAsyncComponent(() => import('./LegacyTradingLab.vue'))
const profiles=ref<string[]>(["default"]),offline=ref(false)
const tabs = [
  'Overview',
  'Model Intelligence',
  'Decision Replay',
  'Experiments',
] as const
const tab = ref<(typeof tabs)[number]>('Overview'),
  history = ref<Summary[]>([]),
  id = ref(''),
  run = ref<Report>(),
  error = ref(''),
  busy = ref(false),
  legacy = ref(false),
  example = ref(0)
const comparator = ref(''),
  compared = ref<Report>(),
  comparisonError = ref('')
const chartMode = ref('Equity'),
  custom = ref(false),
  plan = ref<{
    manifest: Manifest
    issues: string[]
    estimated_seconds: number | null
  }>(),
  configError = ref(''),
  imported = computed(() => id.value.startsWith('import-'))
const cfg = reactive<Design>({
  name: 'SPY historical comparison',
  profile:'default',
  output_tokens: 384,
  sessions: 60,
  initial: 10000,
  fee_bps: 5,
  slip_bps: 2,
  scenario: 'continuous',
  allow_reconstructed: false,
  start: null,
  end: null,
})
const artifact = ref<HTMLInputElement>(),
  last = computed(() => run.value?.days.at(-1)),
  fixed = computed(() => run.value?.days[example.value])
const manifest = computed(() => run.value?.manifest),
  design = computed(() => manifest.value?.design)
const routes = (suffix = '') => 'experiments/' + id.value + suffix
const dates = computed(() =>
  run.value?.days.length
    ? [run.value.days[0].day, ...run.value.days.map((d) => d.next_session)]
    : [],
)
const chartSeries = computed(() =>
  strategies.map((s) => {
    const initial = design.value?.initial ?? 1
    let peak = initial
    const values = (run.value?.days ?? []).map((d) => {
      const v = d.strategies[s].equity
      peak = Math.max(peak, v)
      return chartMode.value === 'Return'
        ? (v / initial - 1) * 100
        : chartMode.value === 'Drawdown'
          ? (v / peak - 1) * 100
          : chartMode.value === 'Exposure'
            ? d.strategies[s].exposure * 100
            : v
    })
    return {
      name: names[s],
      values: [chartMode.value === 'Equity' ? initial : 0, ...values],
    }
  }),
)
const financial = [
  ['total_return', 'Return', '%'],
  ['pnl', 'PnL', '$'],
  ['max_drawdown', 'Max drawdown', '%'],
  ['volatility', 'Annualized volatility', '%'],
  ['sharpe', 'Sharpe ratio', ''],
  ['average_exposure', 'Mean exposure', '%'],
  ['turnover', 'Turnover', '×'],
  ['total_costs', 'Execution costs', '$'],
  ['transactions', 'Transactions', '#'],
  ['excess', 'Excess over SPY', '%'],
]
const intelligence = [
  ['adherence', 'Instruction checks passed'],
  ['error_rate', 'Instruction error rate'],
  ['schema', 'Valid schema'],
  ['coherent', 'Action / exposure consistency'],
  ['grounded_ids', 'Valid evidence references'],
  ['risk_present', 'Risk mentioned'],
  ['coverage', 'Prediction coverage'],
  ['accuracy', 'Directional accuracy'],
]
watch([comparator, id], async () => {
  compared.value = undefined
  comparisonError.value = ''
  const key = comparator.value
  if (!key || !id.value || !run.value || id.value === key) return
  try {
    const other = await research<Report>('experiments/' + key)
    if (comparator.value !== key || !run.value) return
    const signature = (m: Manifest) =>
      JSON.stringify([
        m.dataset,
        m.code,
        m.models,
        m.dates,
        m.design.initial,
        m.design.fee_bps,
        m.design.slip_bps,
      ])
    if (signature(other.manifest) !== signature(run.value.manifest)) {
      comparisonError.value =
        'Different methodology, execution assumptions, models or dates. Inspect each experiment separately.'
      return
    }
    compared.value = other
  } catch (e) {
    comparisonError.value = String(e)
  }
})
function fmt(v: number | null | undefined, unit: string) {
  return unit === '%'
    ? percent(v)
    : unit === '$'
      ? money(v)
      : number(v, unit === '#' ? 0 : 2)
}
let timer: ReturnType<typeof setTimeout>,
  alive = true
async function refresh() {
  history.value = await research<Summary[]>('experiments')
  if (!id.value && history.value.length) id.value = history.value[0].id
  else if(id.value){
    const summary=history.value.find(h=>h.id===id.value)
    if(!run.value || (summary && (summary.status!==run.value.status || (summary.detail!=null && (summary.detail!==run.value.detail || summary.checkpoints!==run.value.days.length))))) await detail()
  }
}
async function detail() {
  const key = id.value
  if (!key) return
  const data = await research<Report>('experiments/' + key)
  if (id.value === key) run.value = data
}
async function poll() {
  try {
    await refresh()
  } catch (e) {
    error.value = String(e)
  } finally {
    if (alive && !offline.value) timer = setTimeout(poll, 3500)
  }
}
onMounted(async()=>{
  try{const mode=await research<{offline:boolean;choices:string[]}>('experiments/profiles')
    profiles.value=mode.choices;offline.value=mode.offline
  }catch(e){error.value=String(e)}
  await poll()
})
onBeforeUnmount(() => {
  alive = false
  clearTimeout(timer)
})
watch(id, () => {
  run.value = undefined
  example.value = 0
  detail().catch((e) => (error.value = String(e)))
})
watch(cfg, () => {
  plan.value = undefined
  configError.value = ''
})
watch(custom, () => {
  cfg.start = null
  cfg.end = null
  plan.value = undefined
})
async function validate() {
  busy.value = true
  configError.value = ''
  try {
    const signature=JSON.stringify(cfg)
    const result=await research<NonNullable<typeof plan.value>>('experiments/plan', 'POST', cfg)
    if(signature===JSON.stringify(cfg)) plan.value=result
  } catch (e) {
    configError.value = String(e)
  } finally {
    busy.value = false
  }
}
async function command(action: string) {
  if (
    action === 'cancel' &&
    !window.confirm('Cancel this experiment and retain its checkpoints?')
  )
    return
  busy.value = true
  error.value = ''
  try {
    if (action === 'run') {
      id.value = (await research<{ id: string }>('experiments', 'POST', cfg)).id
    } else await research(routes('/' + action), 'POST')
    await detail()
    await refresh()
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
async function loadFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    if (file.size > 110_000_000) throw Error('Bundle exceeds size limit')
    id.value = (
      await research<{ id: string }>(
        'experiments/import',
        'POST',
        JSON.parse(await file.text()),
      )
    ).id
    tab.value = 'Overview'
    await refresh()
    error.value = ''
  } catch (e) {
    error.value = String(e)
  } finally {
    input.value = ''
  }
}
async function download() {
  try {
    const doc = await research(routes('/export'))
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(doc)], { type: 'application/json' }),
    )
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
        <div class="eyebrow">MARKETGPT / RESEARCH</div>
        <h1>Trading Lab</h1>
      </div>
      <div class="commands">
        <select
          v-if="history.length"
          v-model="id"
          aria-label="Active experiment"
        >
          <option v-for="h in history" :key="h.id" :value="h.id">
            {{ h.name }}
          </option>
        </select>
        <button v-if="offline" @click="artifact?.click()">Import bundle</button>
        <button v-else
          @click="
            tab = 'Experiments';
            legacy = false
          "
        >
          New experiment</button
        ><button :disabled="run?.status !== 'completed'" @click="download">
          Export
        </button>
      </div>
      <div class="meta">
        <strong>{{ run?.status ?? 'Draft' }}</strong
        ><span>SPY</span
        ><template v-if="manifest"
          ><span>{{ manifest.dates[0] }} → {{ manifest.dates.at(-1) }}</span
          ><span>{{ manifest.dataset_version }}</span
          ><code :title="run?.id">{{ run?.id.slice(0, 12) }}</code
          ><b v-if="imported">Imported bundle</b></template
        >
      </div>
    </header>
    <nav class="lab-nav" aria-label="Trading Lab tabs">
      <button
        v-for="t in tabs"
        :key="t"
        :aria-current="tab === t ? 'page' : undefined"
        @click="tab = t"
      >
        {{ t }}
      </button>
    </nav>
    <p v-if="error" role="alert" class="issue">
      {{ error }} <button @click="error = ''">Dismiss</button>
    </p>
    <section v-if="tab !== 'Experiments' && !last" class="blank">
      <h2>
        {{ run ? 'Awaiting first checkpoint' : 'No experiment results yet' }}
      </h2>
      <p>
        {{
          run?.detail ??
          'Run a held-out comparison or open a saved experiment bundle.'
        }}
      </p>
      <button @click="tab = 'Experiments'">Open experiments</button>
      <button @click="artifact?.click()">Import bundle</button>
    </section>
    <template v-else-if="tab === 'Overview' && run && last">
      <div class="cards">
        <article
          v-for="s in strategies"
          :key="s"
          :style="{ '--strategy': colors[s] }"
        >
          <h3>{{ names[s] }}</h3>
          <strong>{{ money(last.strategies[s].equity) }}</strong>
          <div :class="(run.metrics[s].pnl ?? 0) >= 0 ? 'gain' : 'loss'">
            {{ money(run.metrics[s].pnl) }} ·
            {{ percent(run.metrics[s].total_return) }}
          </div>
          <small
            >Exposure {{ percent(last.strategies[s].exposure) }} · Max DD
            {{ percent(run.metrics[s].max_drawdown) }}</small
          >
        </article>
      </div>
      <section class="box">
        <div class="section-head">
          <div>
            <div class="eyebrow">PORTFOLIO TRAJECTORIES</div>
            <h2>
              {{ chartMode === 'Equity' ? 'Portfolio value' : chartMode }}
            </h2>
          </div>
          <select v-model="chartMode" aria-label="Chart measure">
            <option
              v-for="v in ['Equity', 'Return', 'Drawdown', 'Exposure']"
              :key="v"
            >
              {{ v }}
            </option>
          </select>
        </div>
        <Chart
          :dates="dates"
          :series="chartSeries"
          :palette="Object.values(colors)"
          :unit="chartMode === 'Equity' ? 'USD' : '%'"
          label="Four independent portfolio trajectories"
        />
      </section>
      <section class="box">
        <h2>Comparative performance</h2>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th v-for="s in strategies" :key="s">{{ names[s] }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="[key, label, unit] in financial" :key="key">
                <th>{{ label }}</th>
                <td v-for="s in strategies" :key="s">
                  {{ fmt(run.metrics[s][key], unit) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <small
          >Volatility and Sharpe require 20 returns. Sharpe assumes a zero
          risk-free rate.</small
        >
      </section>
      <section class="box">
        <h2>Fine-tuning impact</h2>
        <div class="impact">
          <p v-for="s in ['original', 'teacher', 'passive'] as const" :key="s">
            vs {{ names[s] }}
            <b
              >{{
                number(
                  100 *
                    ((run.metrics.specialized.total_return ?? 0) -
                      (run.metrics[s].total_return ?? 0)),
                )
              }}
              pp</b
            >
          </p>
        </div>
      </section>
    </template>
    <template v-else-if="tab === 'Model Intelligence' && run && fixed">
      <section class="box">
        <div class="eyebrow">FIXED-INPUT EVALUATION</div>
        <h2>Same evidence, same portfolio</h2>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>Automatic check</th>
                <th>Original Qwen</th>
                <th>Fine-tuned Qwen</th>
                <th>Difference</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="[key, label] in intelligence" :key="key">
                <th>{{ label }}</th>
                <td v-for="v in variants" :key="v">
                  {{ percent(run.intelligence[v][key]) }}
                </td>
                <td>
                  {{
                    run.intelligence.original[key] != null &&
                    run.intelligence.specialized[key] != null
                      ? number(
                          100 *
                            (run.intelligence.specialized[key]! -
                              run.intelligence.original[key]!),
                        ) + ' pp'
                      : '—'
                  }}
                </td>
              </tr>
              <tr>
                <th>Mean generation latency</th>
                <td v-for="v in variants" :key="v">
                  {{ number(run.intelligence[v].latency) }} s
                </td>
                <td>—</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="box">
        <div class="section-head">
          <h2>Inspect an example</h2>
          <select v-model="example" aria-label="Evaluation session">
            <option v-for="(d, i) in run.days" :key="d.day" :value="i">
              {{ d.day }}
            </option>
          </select>
        </div>
        <details>
          <summary>Shared model input</summary>
          <pre>{{ pretty(fixed.fixed_input) }}</pre>
        </details>
        <div class="pair">
          <div v-for="v in variants" :key="v">
            <h3>{{ names[v] }}</h3>
            <pre>{{ fixed.fixed[v].raw }}</pre>
            <details>
              <summary>Validation</summary>
              <pre>{{ pretty(fixed.fixed[v].checks) }}</pre>
            </details>
          </div>
        </div>
        <details>
          <summary>Teacher reference · imitation target</summary>
          <pre>{{ pretty(fixed.reference) }}</pre>
        </details>
      </section>
      <section class="box">
        <h2>Human assessment</h2>
        <p v-if="!Object.keys(run.human ?? {}).length">
          Unscored. Review factual support, interpretation of risk and
          uncertainty using the blinded rubric.
        </p>
        <template v-else
          ><p>
            {{ Object.keys(run.human ?? {}).length }} blinded reviews recorded.
          </p>
          <pre>{{ pretty(fixed.human ?? {}) }}</pre>
        </template>
        <details>
          <summary>Training record and model identities</summary>
          <pre>{{
            pretty({ models: manifest?.models, training: manifest?.training })
          }}</pre>
        </details>
      </section>
    </template>
    <Replay v-else-if="tab === 'Decision Replay' && run" :key="id" :run="run" />
    <template v-else-if="tab === 'Experiments'">
      <section class="box">
        <div class="section-head">
          <div>
            <div class="eyebrow">EXPERIMENT DESIGN</div>
            <h2>Historical comparison</h2>
          </div>
          <button @click="artifact?.click()">Import bundle</button>
        </div>
        <form v-if="!offline" @submit.prevent="validate">
          <div class="fields">
            <label>Archive, dataset and model profile<select v-model="cfg.profile"><option v-for="name in profiles" :key="name">{{name}}</option></select></label>
            <label
              >Experiment name<input
                v-model.trim="cfg.name"
                required
                maxlength="120" /></label
            ><label
              >Decision window<select v-model="custom">
                <option :value="false">Session preset</option>
                <option :value="true">Custom dates</option>
              </select></label
            ><label v-if="!custom"
              >Sessions<select
                aria-label="Sessions"
                v-model.number="cfg.sessions"
              >
                <option v-for="n in [20, 60, 120, 250]" :value="n" :key="n">
                  {{ n }}
                </option>
              </select></label
            ><template v-else
              ><label
                >First decision<input
                  v-model="cfg.start"
                  type="date"
                  required /></label
              ><label
                >Last decision<input
                  v-model="cfg.end"
                  type="date"
                  required /></label></template
            ><label
              >Market scenario<select v-model="cfg.scenario">
                <option
                  v-for="s in [
                    'continuous',
                    'bullish',
                    'bearish',
                    'sideways',
                    'volatile',
                  ]"
                  :key="s"
                >
                  {{ s }}
                </option>
              </select></label
            >
          </div>
          <details>
            <summary>Capital, execution and archive settings</summary>
            <div class="fields">
              <label
                >Capital per strategy ($)<input
                  type="number"
                  v-model.number="cfg.initial"
                  min="0.01"
                  step="any" /></label
              ><label
                >Commission (bps)<input
                  type="number"
                  v-model.number="cfg.fee_bps"
                  min="0"
                  max="100"
                  step="any" /></label
              ><label
                >Slippage (bps)<input
                  type="number"
                  v-model.number="cfg.slip_bps"
                  min="0"
                  max="100"
                  step="any"
              /></label>
            </div>
            <label
              >Output token budget
              <input
                v-model.number="cfg.output_tokens"
                type="number"
                min="32"
                max="384"
                required
            /></label>
            <p>
              Uses the configured training manifest, its pinned Qwen revision
              and matching adapter.
            </p>
          </details>
          <label class="check"
            ><input type="checkbox" v-model="cfg.allow_reconstructed" />Allow
            retrospective use of reconstructed prices</label
          >
          <p v-if="configError" class="issue">{{ configError }}</p>
          <div v-if="plan">
            <p>
              {{ plan.manifest.eligible }} eligible sessions ·
              {{ plan.manifest.dates.length }} decisions per strategy · up to
              {{ plan.manifest.max_calls }} generations ·
              {{ plan.manifest.source }}
            </p>
            <p>
              Estimated runtime
              {{
                plan.estimated_seconds == null
                  ? 'awaiting a measured comparable run'
                  : number(plan.estimated_seconds) + ' s'
              }}
              · Dataset {{ plan.manifest.dataset_version }}
            </p>
            <details>
              <summary>Registered model identities</summary>
              <pre>{{ pretty(plan.manifest.models) }}</pre>
            </details>
            <p v-for="issue in plan.issues" :key="issue" class="issue">
              {{ issue }}
            </p>
          </div>
          <button :disabled="busy">
            {{ busy ? 'Working…' : 'Validate prerequisites' }}
          </button>
          <button
            type="button"
            class="primary"
            :disabled="busy || !plan || !!plan.issues.length"
            @click="command('run')"
          >
            Run experiment
          </button>
        </form>
      </section>
      <section v-if="run" class="box">
        <div class="section-head">
          <h2>Execution monitor</h2>
          <strong>{{ run.status }}</strong>
        </div>
        <p>{{ run.detail }}</p>
        <progress :value="run.days.length" :max="run.manifest.dates.length" />
        <p>
          {{ run.days.length }} / {{ run.manifest.dates.length }} checkpoints ·
          {{ number((100 * run.days.length) / run.manifest.dates.length, 0) }}%
          · Latest {{ last?.day ?? '—' }}
        </p>
        <p>
          Elapsed {{ number(run.performance.elapsed_seconds) }} s · Checkpoint
          runtime {{ number(run.performance.checkpoint_seconds) }} s · Estimated
          remaining {{ number(run.performance.eta_seconds) }} s · GPU allocated
          {{
            run.performance.gpu_bytes
              ? number(run.performance.gpu_bytes / 1048576) + ' MiB'
              : '—'
          }}
          · Failed generations {{ run.performance.failures }}
        </p>
        <p>
          {{ run.performance.calls }} measured generations ·
          {{ run.performance.hits }} cache hits ·
          {{ number(run.performance.seconds) }} s inference ·
          {{ run.performance.tokens_in }} input /
          {{ run.performance.tokens_out }} output tokens
        </p>
        <div class="commands">
          <button
            v-if="['queued', 'running'].includes(run.status)"
            @click="command('pause')"
          >
            Pause</button
          ><button
            v-if="
              ['running', 'failed', 'paused', 'queued'].includes(run.status)
            "
            @click="command('resume')"
          >
            {{
              run.status === 'failed'
                ? 'Retry failed session'
                : 'Resume / recover'
            }}</button
          ><button
            v-if="
              ['paused', 'failed', 'running', 'queued'].includes(run.status)
            "
            @click="command('cancel')"
          >
            Cancel</button
          ><button v-if="last" @click="tab = 'Overview'">Inspect results</button
          ><a
            v-if="run.status === 'completed'"
            :href="'/api/research/' + routes('/csv')"
            >Download CSV</a
          >
        </div>
        <details>
          <summary>Execution log</summary>
          <pre>{{ pretty(run.logs) }}</pre>
        </details>
      </section>
      <section class="box">
        <h2>Experiment history</h2>
        <p v-if="!history.length">No saved experiments.</p>
        <button
          class="history-row"
          v-for="h in history"
          :key="h.id"
          @click="
            id = h.id;
            tab = 'Overview'
          "
        >
          <b>{{ h.name }}</b
          ><span>{{ h.created.slice(0, 10) }} · {{ h.status }}<small v-if="h.first"> · {{h.first}} → {{h.last}} · {{h.dataset}}</small></span>
        </button>
      </section>
      <section
        v-if="
          run?.status === 'completed' &&
          history.some((h) => h.status === 'completed' && h.id !== id)
        "
        class="box"
      >
        <h2>Compare completed experiments</h2>
        <select v-model="comparator" aria-label="Comparison experiment">
          <option value="">Select experiment</option>
          <option
            v-for="h in history.filter(
              (h) => h.status === 'completed' && h.id !== id,
            )"
            :key="h.id"
            :value="h.id"
          >
            {{ h.name }} · {{ h.id.slice(0, 10) }}
          </option>
        </select>
        <p v-if="comparisonError">{{ comparisonError }}</p>
        <div v-if="compared" class="scroll">
          <table>
            <thead>
              <tr>
                <th>Return</th>
                <th>Active experiment</th>
                <th>Comparison</th>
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
      <details
        class="box"
        v-if="!offline"
        @toggle="legacy = ($event.target as HTMLDetailsElement).open"
      >
        <summary>Earlier Trading Lab runs and forward paper trading</summary>
        <Legacy v-if="legacy" />
      </details>
    </template>
    <details class="box" v-if="manifest">
      <summary>Provenance and scientific limitations</summary>
      <p>{{ manifest.source }} · {{ manifest.teacher }}</p>
      <code>{{ manifest.dataset }}<br />{{ manifest.code }}</code>
      <p v-for="l in manifest.limitations" :key="l">{{ l }}</p>
    </details>
    <input
      ref="artifact"
      hidden
      type="file"
      accept=".json,application/json"
      @change="loadFile"
    />
  </main>
</template>
<style src="../terminal.css"></style>
