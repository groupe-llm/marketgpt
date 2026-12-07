<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { number, pretty, scenarios, type Design, type Plan } from '../experiment'
import { research } from '../research'

defineProps<{ profiles: string[] }>()
const emit = defineEmits<{ started: [id: string]; import: [] }>()

const cfg = reactive<Design>({
  name: 'Comparaison historique SPY',
  profile: 'default',
  output_tokens: 384,
  sessions: 60,
  initial: 10000,
  fee_bps: 5,
  slip_bps: 2,
  min_trade: 0.02,
  scenario: 'continuous',
  allow_reconstructed: false,
  start: null,
  end: null,
})
const custom = ref(false),
  plan = ref<Plan>(),
  error = ref(''),
  busy = ref(false)

watch(cfg, () => {
  plan.value = undefined
  error.value = ''
})
watch(custom, () => {
  cfg.start = null
  cfg.end = null
  plan.value = undefined
})

async function validate() {
  busy.value = true
  error.value = ''
  try {
    const signature = JSON.stringify(cfg)
    const result = await research<Plan>('experiments/plan', 'POST', cfg)
    if (signature === JSON.stringify(cfg)) plan.value = result
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}

async function start() {
  busy.value = true
  error.value = ''
  try {
    emit('started', (await research<{ id: string }>('experiments', 'POST', cfg)).id)
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="box">
    <div class="section-head">
      <div>
        <div class="eyebrow">PLAN D'EXPÉRIENCE</div>
        <h2>Comparaison historique</h2>
      </div>
      <button type="button" @click="emit('import')">Importer un bundle</button>
    </div>
    <form @submit.prevent="validate">
      <div class="fields">
        <label
          >Archive, jeu de données et profil de modèle<select v-model="cfg.profile">
            <option v-for="name in profiles" :key="name">{{ name }}</option>
          </select></label
        >
        <label>Nom de l'expérience<input v-model.trim="cfg.name" required maxlength="120" /></label>
        <label
          >Fenêtre de décision<select v-model="custom">
            <option :value="false">Nombre de séances</option>
            <option :value="true">Dates choisies</option>
          </select></label
        >
        <label v-if="!custom"
          >Séances<select v-model.number="cfg.sessions" aria-label="Séances">
            <option v-for="n in [20, 60, 120, 250]" :key="n" :value="n">{{ n }}</option>
          </select></label
        >
        <template v-else>
          <label>Première décision<input v-model="cfg.start" type="date" required /></label>
          <label>Dernière décision<input v-model="cfg.end" type="date" required /></label>
        </template>
        <label
          >Scénario de marché<select v-model="cfg.scenario">
            <option v-for="(label, key) in scenarios" :key="key" :value="key">{{ label }}</option>
          </select></label
        >
      </div>
      <details>
        <summary>Capital, exécution et archive</summary>
        <div class="fields">
          <label
            >Capital par stratégie ($)<input
              v-model.number="cfg.initial"
              type="number"
              min="0.01"
              step="any"
          /></label>
          <label
            >Commission (pb)<input
              v-model.number="cfg.fee_bps"
              type="number"
              min="0"
              max="100"
              step="any"
          /></label>
          <label
            >Glissement (pb)<input
              v-model.number="cfg.slip_bps"
              type="number"
              min="0"
              max="100"
              step="any"
          /></label>
          <label
            >Rééquilibrage minimal (part du portefeuille)<input
              v-model.number="cfg.min_trade"
              type="number"
              min="0"
              max="0.5"
              step="0.005"
          /></label>
        </div>
        <label
          >Budget de tokens en sortie
          <input v-model.number="cfg.output_tokens" type="number" min="32" max="384" required
        /></label>
        <p>
          Utilise le manifeste d'entraînement configuré, la révision Qwen épinglée et l'adaptateur
          correspondant. En dessous du rééquilibrage minimal, aucune transaction n'est passée.
        </p>
      </details>
      <label class="check"
        ><input v-model="cfg.allow_reconstructed" type="checkbox" />Accepter l'usage rétrospectif
        des cours reconstruits</label
      >
      <p v-if="error" class="issue">{{ error }}</p>
      <div v-if="plan">
        <p>
          {{ plan.manifest.eligible }} séances éligibles ·
          {{ plan.manifest.dates.length }} décisions par stratégie · au plus
          {{ plan.manifest.max_calls }} générations ·
          {{ plan.manifest.source }}
        </p>
        <p>
          Durée estimée
          {{
            plan.estimated_seconds == null
              ? 'en attente d’une expérience comparable mesurée'
              : number(plan.estimated_seconds) + ' s'
          }}
          · Données {{ plan.manifest.dataset_version }}
        </p>
        <details>
          <summary>Identité des modèles enregistrés</summary>
          <pre>{{ pretty(plan.manifest.models) }}</pre>
        </details>
        <p v-for="issue in plan.issues" :key="issue" class="issue">{{ issue }}</p>
      </div>
      <button :disabled="busy">{{ busy ? 'Vérification…' : 'Vérifier les prérequis' }}</button>
      <button
        type="button"
        class="primary"
        :disabled="busy || !plan || !!plan.issues.length"
        @click="start"
      >
        Lancer l'expérience
      </button>
    </form>
  </section>
</template>
