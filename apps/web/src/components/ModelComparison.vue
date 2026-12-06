<script setup lang="ts">
import { defineAsyncComponent, computed, onMounted, ref, watch } from 'vue'
import { research, usd, pct, type Run } from '../research'
const ResearchChart = defineAsyncComponent(() => import('./ResearchChart.vue'))
const props = defineProps<{ lab?: boolean; day?: string }>()
const date = ref(props.day ?? ''),
  model = ref('both'),
  busy = ref(false),
  error = ref(''),
  session = ref('')
const answer = ref<{
  cutoff: string
  evidence: unknown
  answers: Record<
    string,
    {
      response?: string
      unavailable?: string
      latency_s?: number
      identity?: unknown
    }
  >
}>()
const info = ref<{
  base: string
  revision: string
  training: null | {
    train_examples: number
    trainable: number
    elapsed_s: number
    training_loss: number
    validation: { eval_loss: number }
    config: { epochs: number; nf4: boolean }
  }
  fixed: unknown
  portfolios: null | Record<string, Run>
}>()
watch(
  () => props.day,
  (d) => {
    date.value = d ?? ''
  },
)
watch([date, model], () => {
  answer.value = undefined
  error.value = ''
})
onMounted(async () => {
  try {
    info.value = await research('specialization')
  } catch (e) {
    error.value = String(e)
  }
})
async function compare() {
  const selected = date.value,
    variant = model.value
  busy.value = true
  error.value = ''
  try {
    const r = await research<NonNullable<typeof answer.value>>(
      'interpret?day=' + selected + '&model=' + variant,
      'POST',
    )
    if (date.value === selected && model.value === variant) answer.value = r
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
const pair = computed(() => info.value?.portfolios)
const days = computed(() =>
  Object.keys(pair.value?.original.journal ?? {}).filter(
    (d) =>
      pair.value?.original.journal[d].outcome &&
      pair.value?.specialized.journal[d]?.outcome,
  ),
)
const curves = computed(() => {
  const p = pair.value
  if (!p) return []
  return [
    {
      name: 'Qwen original',
      values: [
        p.original.config.initial,
        ...days.value.map((d) => p.original.journal[d].outcome!.equity),
      ],
    },
    {
      name: 'Qwen spécialisé',
      values: [
        p.specialized.config.initial,
        ...days.value.map((d) => p.specialized.journal[d].outcome!.equity),
      ],
    },
    {
      name: 'SPY passif',
      values: [
        p.original.config.initial,
        ...days.value.map((d) => p.original.journal[d].outcome!.benchmark),
      ],
    },
  ]
})
</script>
<template>
  <details :open="lab" class="model-comparison">
    <summary>
      {{
        lab
          ? 'Entraînement et comparaison Qwen'
          : 'Interroger les variantes Qwen sur une archive SPY'
      }}
    </summary>
    <p v-if="info">
      {{ info.base }} · révision {{ info.revision.slice(0, 10) }} ·
      {{
        info.training
          ? 'Adaptateur enregistré'
          : 'Adaptateur spécialisé indisponible'
      }}
    </p>
    <template v-if="lab"
      ><p v-if="info?.training">
        {{ info.training.config.nf4 ? 'QLoRA' : 'LoRA' }} ·
        {{ info.training.train_examples }} exemples ·
        {{ info.training.config.epochs }} époques ·
        {{ info.training.trainable }} paramètres entraînés ·
        {{ info.training.elapsed_s.toFixed(1) }} s · pertes apprentissage /
        validation {{ info.training.training_loss.toFixed(3) }} /
        {{ info.training.validation.eval_loss.toFixed(3) }}
      </p>
      <p v-if="!pair">Aucun replay comparatif enregistré.</p>
      <template v-else>
        <p class="notice">{{ pair.original.manifest.source }}</p>
        <p v-for="(r, v) in pair" :key="v">
          {{ v }} · {{ r.status }} · {{ usd(r.metrics.final) }} · rendement
          {{ pct(r.metrics.total_return) }} · repli
          {{ pct(r.metrics.max_drawdown) }} · frais {{ usd(r.metrics.fees) }} ·
          {{ r.metrics.sessions }} séances
        </p>
        <ResearchChart
          v-if="days.length"
          :dates="[
            days[0],
            ...days.map((d) => pair!.original.journal[d].outcome!.session),
          ]"
          :series="curves"
          label="Deux portefeuilles Qwen et SPY"
        />
        <label
          >Décision
          <select v-model="session">
            <option value="">Choisir une séance</option>
            <option v-for="d in days" :key="d">{{ d }}</option>
          </select></label
        >
        <div v-if="session" v-for="(r, v) in pair" :key="v">
          <h3>{{ v }}</h3>
          <p>{{ r.journal[session]?.decision.allocation.justification }}</p>
          <details>
            <summary>Contexte, décision et résultat</summary>
            <pre>{{ JSON.stringify(r.journal[session], null, 2) }}</pre>
          </details>
        </div></template
      >
      <details v-if="info?.fixed">
        <summary>Scores à entrées identiques</summary>
        <pre>{{ JSON.stringify(info.fixed, null, 2) }}</pre>
      </details> </template
    ><template v-else
      ><p>Scénario commun · 10 000 USD, exposition initiale de 50 %.</p>
      <form @submit.prevent="compare">
        <input
          aria-label="Séance SPY"
          type="date"
          required
          v-model="date"
        /><select aria-label="Modèle" v-model="model">
          <option value="both">Comparer les deux</option>
          <option value="original">Qwen original</option>
          <option value="specialized">Qwen spécialisé</option></select
        ><button :disabled="busy">
          {{ busy ? 'Inférence…' : 'Analyser' }}
        </button>
      </form>
      <template v-if="answer"
        ><details>
          <summary>Entrées communes · {{ answer.cutoff }}</summary>
          <pre>{{ JSON.stringify(answer.evidence, null, 2) }}</pre>
        </details>
        <div v-for="(r, v) in answer.answers" :key="v">
          <h3>{{ v }}</h3>
          <p>{{ r.unavailable }}</p>
          <pre v-if="r.response">{{ r.response }}</pre>
          <small v-if="r.latency_s"
            >{{ r.latency_s.toFixed(2) }} s · {{ r.identity }}</small
          >
        </div></template
      ></template
    >
    <p role="alert" v-if="error">{{ error }}</p>
  </details>
</template>
<style scoped>
.model-comparison {
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  margin: 12px 0;
}
.model-comparison summary {
  cursor: pointer;
}
.model-comparison pre {
  white-space: pre-wrap;
  overflow: auto;
  max-height: 300px;
}
.model-comparison form {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
