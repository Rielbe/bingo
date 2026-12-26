<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ number: number; cells: number[]; drawn: Set<number> }>()
const missing = computed(() => props.cells.filter((n) => n && !props.drawn.has(n)).length)
const status = computed(() =>
  missing.value === 0 ? '¡Bingo!' : missing.value === 1 ? 'Falta 1' : `Faltan ${missing.value}`,
)
</script>

<template>
  <article :class="{ win: !missing }">
    <header><h3>Cartón {{ number }}</h3><span>{{ status }}</span></header>
    <div class="grid">
      <span v-for="(n, i) in cells" :key="i" :class="{ no: !n, on: drawn.has(n) }">{{ n || '' }}</span>
    </div>
  </article>
</template>

<style scoped>
article { background: #fff; color: var(--ink); border-radius: 14px; padding: 12px; }
article.win { outline: 5px solid var(--sun); }
header { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; margin-bottom: 8px; }
header span { font-size: 14px; flex: none; }
.grid { display: grid; grid-template-columns: repeat(9, minmax(0, 1fr)); gap: 2px; background: var(--red); border: 2px solid var(--red); }
.grid span { aspect-ratio: 4/5; background: #fff; display: grid; place-items: center; font: 400 clamp(16px, 4.4vw, 20px)/1 var(--display); }
.grid .no { background: var(--soft); }
.grid .on { background: radial-gradient(circle, var(--sun) 0 62%, #fff 64%); }
</style>
