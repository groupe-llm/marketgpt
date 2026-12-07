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
      <details>
        <summary>Historique des cours, signaux admis et horodatage des sources</summary>
        <Chart
          :dates="d.history.map((b) => b.session)"
          :series="[{ name: 'SPY', values: d.history.map((b) => b.close) }]"
          label="Clôtures historiques de SPY"
        />
        <pre>{{ pretty({ signals: d.signals, sources: d.sources }) }}</pre>
      </details>
    </section>
    <section class="box">
      <div class="eyebrow">02 / DÉCISIONS INDÉPENDANTES</div>
      <h2>Ordres des portefeuilles</h2>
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
