<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { research,usd,pct,type Snapshot } from '../research'
import ResearchChart from './ResearchChart.vue'
const day=ref(new Date().toISOString().slice(0,10)),source=ref('team'),snapshot=ref<Snapshot>(),error=ref(''),busy=ref(false)
let sequence=0
watch([day,source],async()=>{
 const token=++sequence; busy.value=true; error.value='';snapshot.value=undefined
 try {const data=await research<Snapshot>('intelligence?day='+day.value+'&source='+source.value);if(token===sequence)snapshot.value=data}
 catch(e){if(token===sequence)error.value=String(e)}finally{if(token===sequence)busy.value=false}
},{immediate:true})
const prices=computed(()=>snapshot.value?.history??[])
const latest=computed(()=>prices.value.at(-1))
const change=computed(()=>prices.value.length>1?latest.value!.close/prices.value.at(-2)!.close-1:null)
const trend=computed(()=>prices.value.length<2?'Indisponible':latest.value!.close>prices.value[0].close?'En hausse':latest.value!.close<prices.value[0].close?'En baisse':'Stable')
const sentiment=computed(()=>{const items=snapshot.value?.news.flatMap(n=>typeof n.sentiment==='number'?[n.sentiment]:[])??[];return items.length?(items.reduce((a,b)=>a+b)/items.length).toFixed(2):'Indisponible'})
</script>
<template><main class="research"><header><div><h1>Market Intelligence</h1><p>Les informations disponibles sur SPY à la date choisie.</p></div>
<div class="filters"><label>Source<select v-model="source"><option value="team">Modules de l’équipe</option><option value="archive">Archive horodatée</option></select></label><label>Observation<input v-model="day" type="date"></label></div></header>
<p v-if="busy" role="status">Chargement des observations…</p><p v-if="error" role="alert">{{error}}</p>
<template v-if="snapshot"><p class="notice" v-if="snapshot.kind==='fixture'">Données synthétiques · démonstration pédagogique</p><p v-for="issue in snapshot.issues" :key="issue" role="alert">{{issue}}</p>
<div class="kpis"><div><small>Dernière clôture · SPY</small><strong>{{latest?usd(latest.close):'Indisponible'}}</strong><small>{{latest?.session}}</small></div><div><small>Variation sur une séance</small><strong>{{change===null?'—':pct(change)}}</strong></div><div><small>Tendance sur la fenêtre</small><strong>{{trend}}</strong></div><div><small>Sentiment moyen · −1 à +1</small><strong>{{sentiment}}</strong></div></div>
<section><h2>Prix observé</h2><ResearchChart v-if="prices.length" :dates="prices.map(p=>p.session)" :series="[{name:'Clôture SPY',values:prices.map(p=>p.close)}]" label="Cours de clôture de SPY en dollars"/><p v-else>Aucun prix disponible.</p></section>
<div class="split"><section><h2>Actualités disponibles</h2><article v-for="n in snapshot.news" :key="n.headline+n.published_at"><small>{{n.source}} · {{n.published_at}}</small><h3><a v-if="n.url && /^https?:\/\//i.test(n.url)" :href="n.url" target="_blank" rel="noopener noreferrer">{{n.headline}}</a><template v-else>{{n.headline}}</template></h3><p>{{n.summary}}</p><small>Sentiment {{n.sentiment??'—'}} · Pertinence {{n.relevance??'—'}}</small></article><p v-if="!snapshot.news.length">Aucun article disponible.</p></section><section><h2>Signaux des modèles</h2><p>MLP et Transformer · aucune prévision hors échantillon vérifiée.</p><h3>Synthèse du LLM</h3><p>Aucune synthèse enregistrée pour cette observation.</p></section></div>
<details><summary>Indicateurs et provenance</summary><p>{{snapshot.source}} · {{snapshot.version}} · {{snapshot.cutoff}}</p><dl v-if="snapshot.indicators"><template v-for="(v,k) in snapshot.indicators" :key="k"><dt>{{k}}</dt><dd>{{Number(v).toFixed(3)}}</dd></template></dl></details></template></main></template>
