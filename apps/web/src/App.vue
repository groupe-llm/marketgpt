<script setup lang="ts">
import { defineAsyncComponent, onBeforeUnmount, ref } from 'vue'
import ChatView from './components/ChatView.vue'
import Sidebar from './components/Sidebar.vue'

const Intelligence = defineAsyncComponent(
  () => import('./components/Intelligence.vue'),
)
const TradingLab = defineAsyncComponent(
  () => import('./components/TradingLab.vue'),
)
const tabs = [
  { id: 'assistant', label: 'Market Assistant' },
  { id: 'intelligence', label: 'Market Intelligence' },
  { id: 'lab', label: 'Trading Lab' },
]
const page = ref('')
const assistantOpened = ref(false)
function navigate() {
  page.value =
    tabs.find((t) => t.id === location.hash.slice(1).split('?')[0])?.id ??
    'assistant'
  if (page.value === 'assistant') assistantOpened.value = true
}
navigate()
window.addEventListener('hashchange', navigate)
onBeforeUnmount(() => window.removeEventListener('hashchange', navigate))
const sidebarOpen = ref(false)
</script>

<template>
  <nav class="workspace-nav" aria-label="Navigation principale">
    <b><i class="brand-mark" aria-hidden="true"></i>MarketGPT</b
    ><a
      v-for="t in tabs"
      :key="t.id"
      :href="'#' + t.id"
      :aria-current="page === t.id ? 'page' : undefined"
      >{{ t.label }}</a
    >
  </nav>
  <Intelligence v-if="page === 'intelligence'" /><TradingLab
    v-if="page === 'lab'"
  />
  <div v-if="assistantOpened" v-show="page === 'assistant'" class="shell">
    <Sidebar :open="sidebarOpen" @close="sidebarOpen = false" />
    <div v-if="sidebarOpen" class="scrim" @click="sidebarOpen = false" />
    <main class="main">
      <ChatView @open-sidebar="sidebarOpen = true" />
    </main>
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  height: calc(100dvh - 56px);
}
.main {
  min-width: 0;
  height: calc(100dvh - 56px);
}
.scrim {
  display: none;
}

@media (max-width: 860px) {
  .shell {
    grid-template-columns: minmax(0, 1fr);
  }
  .scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 20;
    background: rgba(0, 0, 0, 0.45);
  }
}
</style>
