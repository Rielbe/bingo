<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import BingoCard from './BingoCard.vue'

const props = defineProps<{ cards: number[][]; drawn: Set<number> }>()

const GAP = 10
/** Width of a card divided by its height. */
const SHAPE = 2.1
/** Narrower than this the numbers are hard to read: better to scroll. */
const MIN_WIDTH = 170
const MAX_WIDTH = 520

const box = ref<HTMLElement>()
const size = ref({ width: 0, height: 0 })
const observer = new ResizeObserver(([entry]) => {
  const { width, height } = entry!.contentRect
  size.value = { width, height }
})
onMounted(() => observer.observe(box.value!))
onUnmounted(() => observer.disconnect())

/** The columns that let the cards be as big as possible without scrolling. */
const layout = computed(() => {
  const { width, height } = size.value
  const count = props.cards.length
  const widthFor = (columns: number) => Math.floor((width - GAP * (columns - 1)) / columns)
  let best = { columns: 1, width: 0 }
  for (let columns = 1; columns <= count; columns++) {
    const rows = Math.ceil(count / columns)
    const fitting = Math.floor(((height - GAP * (rows - 1)) / rows) * SHAPE)
    const card = Math.min(MAX_WIDTH, widthFor(columns), fitting)
    if (card > best.width) best = { columns, width: card }
  }
  if (best.width >= MIN_WIDTH) return best
  const columns = Math.max(1, Math.floor((width + GAP) / (MIN_WIDTH + GAP)))
  return { columns, width: widthFor(columns) }
})
</script>

<template>
  <div
    ref="box"
    class="cards"
    :style="{ '--columns': layout.columns, '--card': `${layout.width}px`, '--gap': `${GAP}px`, '--shape': SHAPE }"
  >
    <BingoCard v-for="(cells, i) in cards" :key="i" :number="i + 1" :cells="cells" :drawn="drawn" />
  </div>
</template>

<style scoped>
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr));
  gap: 16px;
}
/* Same condition as in styles.css: the game fits the window. */
@media (min-width: 641px) and (min-height: 540px) {
  .cards {
    grid-template-columns: repeat(var(--columns), var(--card));
    gap: var(--gap);
    place-content: start center;
    /* Room for the outline of a winning card. */
    padding: 5px;
    overflow-y: auto;
  }
}
</style>
