<script setup lang="ts">
import { ref } from 'vue'
import ChatView from './components/ChatView.vue'
import Sidebar from './components/Sidebar.vue'

const sidebarOpen = ref(false)
</script>

<template>
  <div class="shell">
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
  grid-template-columns: 280px minmax(0, 1fr);
  height: 100dvh;
}
.main { min-width: 0; height: 100dvh; }
.scrim { display: none; }

@media (max-width: 860px) {
  .shell { grid-template-columns: minmax(0, 1fr); }
  .scrim { display: block; position: fixed; inset: 0; z-index: 20; background: rgba(0, 0, 0, 0.45); }
}
</style>
