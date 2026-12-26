<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppDialog from './components/AppDialog.vue'
import GameView from './components/GameView.vue'
import HistoryView from './components/HistoryView.vue'
import RecordView from './components/RecordView.vue'
import SetupView from './components/SetupView.vue'
import { api } from './api'
import { ask } from './dialog'
import { error, games, loaded, openGame, play, refresh } from './games'
import { view } from './view'

/** Game on screen; once finished, it stays until another one starts. */
const shownId = ref<string>()
const game = computed(() => openGame.value ?? games.value.find((g) => g.id === shownId.value))

function show(next: 'play' | 'history') {
  if (next === 'play' && view.value !== 'play') shownId.value = openGame.value?.id
  view.value = next
  scrollTo(0, 0)
}

watch(openGame, (open) => {
  if (open) shownId.value = open.id
})

async function newGame() {
  const current = openGame.value
  if (current) {
    const yes = await ask({
      title: 'Hay una partida en juego',
      text: 'Si empiezas otra, la actual se guardará en el historial sin bingo.',
      ok: 'Empezar otra',
      cancel: 'Seguir con la actual',
    })
    if (yes && !(await play(() => api.finish(current.id)))) return
  }
  view.value = 'play'
  shownId.value = openGame.value?.id
  scrollTo(0, 0)
}

void refresh()
</script>

<template>
  <header class="top">
    <b>Bingo</b>
    <nav aria-label="Secciones">
      <button :aria-current="view === 'play' ? 'page' : undefined" @click="show('play')">Partida</button>
      <button :aria-current="view === 'history' ? 'page' : undefined" @click="show('history')">Historial</button>
    </nav>
  </header>
  <main>
    <p v-if="error" class="error" role="alert">
      {{ error }}
      <button v-if="!loaded" @click="refresh">Reintentar</button>
    </p>
    <template v-if="loaded">
      <HistoryView v-if="view === 'history'" @again="newGame" @resume="show('play')" />
      <RecordView v-else-if="view === 'record'" @done="show('play')" />
      <GameView v-else-if="game" :key="game.id" :game="game" @again="newGame" />
      <SetupView v-else />
    </template>
  </main>
  <AppDialog />
</template>

<style scoped>
.top, main { max-width: 1240px; margin: auto; padding: 16px max(16px, 3vw); }
main { padding-bottom: 56px; }
.top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.top b { font: 400 24px var(--display); }
nav { display: flex; gap: 6px; }
nav button[aria-current='page'] { background: #fff; color: var(--ink); }
.error { background: #fff; color: var(--ink); border-radius: 12px; padding: 10px 16px; margin-bottom: 16px; font-weight: 700; }
@media (min-width: 641px) and (min-height: 540px) {
  .top, main { width: 100%; max-width: max(1240px, 150dvh); margin: 0 auto; padding-block: 12px; }
  main { flex: 1; min-height: 0; display: flex; flex-direction: column; padding-top: 0; }
}
</style>
