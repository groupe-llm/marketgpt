<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from 'vue'
import {
  strategies,
  names,
  colors,
  money,
  number,
  percent,
  pretty,
  type Report,
} from '../experiment'
const Chart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ run: Report }>()
const index = ref(0),
  reveal = ref(false),
  playing = ref(false),
  speed = ref(1800)
const d = computed(() => props.run.days[index.value])
let timer: ReturnType<typeof setTimeout>
function step(delta: number) {
  playing.value = false
  index.value = Math.max(
    0,
    Math.min(props.run.days.length - 1, index.value + delta),
  )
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
          <div class="eyebrow">DECISION REPLAY</div>
          <h2>{{ d.day }}</h2>
        </div>
        <span>Session {{ index + 1 }} / {{ run.days.length }}</span>
      </div>
      <input
        aria-label="Historical session"
        type="range"
        min="0"
        :max="run.days.length - 1"
        v-model.number="index"
        @input="playing = false"
      />
      <div class="commands">
        <button
          aria-label="Previous session"
          :disabled="index === 0"
          @click="step(-1)"
        >
          ← Previous</button
        ><button @click="playing = !playing">
          {{ playing ? 'Pause' : 'Play' }}</button
        ><button :disabled="index === run.days.length - 1" @click="step(1)">
          Next →</button
        ><select aria-label="Playback speed" v-model="speed">
          <option :value="3600">0.5×</option>
          <option :value="1800">1×</option>
          <option :value="900">2×</option></select
        ><select
          aria-label="Decision date"
          v-model="index"
          @change="playing = false"
        >
          <option v-for="(r, i) in run.days" :key="r.day" :value="i">
            {{ r.day }}
          </option>
        </select>
      </div>
    </section>
    <section class="box">
      <div class="eyebrow">01 / MARKET CONTEXT</div>
      <div class="section-head">
        <h2>SPY at decision time</h2>
        <strong>{{ money(d.history.at(-1)?.close) }}</strong>
      </div>
      <small>{{ d.cutoff }} · {{ run.manifest.source }}</small>
      <div class="impact">
        <p>
          Recent return <b>{{ percent(Number(d.signals.price_return)) }}</b>
        </p>
        <p>
          Daily volatility
          <b>{{ percent(Number(d.signals.daily_volatility)) }}</b>
        </p>
        <p>
          Open to close
          <b>{{ percent(Number(d.signals.last_open_to_close)) }}</b>
        </p>
      </div>
      <details>
        <summary>Price history, eligible signals and source timestamps</summary>
        <Chart
          :dates="d.history.map((b) => b.session)"
          :series="[{ name: 'SPY', values: d.history.map((b) => b.close) }]"
          label="Historical SPY closes"
        />
        <pre>{{ pretty({ signals: d.signals, sources: d.sources }) }}</pre>
      </details>
    </section>
    <section class="box">
      <div class="eyebrow">02 / INDEPENDENT DECISIONS</div>
      <h2>Portfolio instructions</h2>
      <div class="cards">
        <article
          v-for="s in strategies"
          :key="s"
          :style="{ '--strategy': colors[s] }"
        >
          <h3>{{ names[s] }}</h3>
          <strong>{{ d.strategies[s].allocation.action.toUpperCase() }}</strong>
          <div>
            {{ percent(d.strategies[s].previous_exposure) }} →
            {{ percent(d.strategies[s].allocation.target) }}
          </div>
          <p>{{ d.strategies[s].allocation.justification }}</p>
          <details>
            <summary>Inspect decision</summary>
            <small
              >Pre-decision cash {{ money(d.strategies[s].before.cash) }} ·
              {{ number(d.strategies[s].before.shares, 4) }} shares</small
            >
            <p v-if="s === 'teacher'">
              {{ run.manifest.teacher }} · Trend outside ±0.5% selects 75% or
              25%, otherwise 50%. Conflict, reversal or daily volatility above
              1.5% caps exposure at 50%.
            </p>
            <p>{{ d.strategies[s].allocation.evidence?.join(', ') }}</p>
            <p v-for="risk in d.strategies[s].allocation.risks" :key="risk">
              {{ risk }}
            </p>
            <p v-if="d.strategies[s].inference">
              Confidence {{ percent(d.strategies[s].allocation.confidence) }} ·
              {{ number(d.strategies[s].inference?.seconds) }} s generation
            </p>
          </details>
        </article>
      </div>
    </section>
    <section class="box outcome">
      <div class="eyebrow">03 / NEXT SESSION</div>
      <div class="section-head">
        <h2>{{ reveal ? d.next_session : 'Market outcome' }}</h2>
        <button class="primary" @click="reveal = !reveal">
          {{ reveal ? 'Hide outcome' : 'Reveal market outcome' }}
        </button>
      </div>
      <Transition name="reveal"
        ><div v-if="reveal">
          <p>
            Open {{ money(d.open) }} → Close {{ money(d.close) }} ·
            {{ percent(d.close / d.open - 1) }}
          </p>
          <div class="scroll">
            <table>
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Shares filled</th>
                  <th>Fill price</th>
                  <th>Costs</th>
                  <th>Session PnL</th>
                  <th>Equity</th>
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
                        (d.strategies[s].fill?.fee ?? 0) +
                          (d.strategies[s].fill?.slippage ?? 0),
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
            Continue to next session →
          </button>
        </div></Transition
      >
    </section>
  </div>
</template>
