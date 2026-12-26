<script setup lang="ts">
import { computed } from 'vue'
import { api, type Game } from '../api'
import { ask } from '../dialog'
import { attempt, games, joinNames, prizeText, refresh } from '../games'

defineEmits<{ again: []; resume: [] }>()

const date = new Intl.DateTimeFormat('es-ES', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit',
})

// Card numbers change hands every game, so only names count.
const ranking = computed(() => {
  const wins = new Map<string, number>()
  for (const game of games.value) {
    if (game.mode === 'app') continue
    for (const name of game.bingo ?? []) wins.set(name, (wins.get(name) ?? 0) + 1)
  }
  return [...wins].sort((a, b) => b[1] - a[1])
})

function title(game: Game) {
  if (game.bingo) return prizeText('Bingo', game, game.bingo)
  return game.end === null ? 'En juego' : 'Sin bingo'
}

function lineText(game: Game) {
  if (!game.line) return 'nadie'
  return joinNames(game.line) || 'cantada, sin nombre'
}

async function remove(game: Game) {
  const yes = await ask({
    title: '¿Borrar esta partida?',
    text: 'Desaparecerá del historial y no se podrá recuperar.',
    ok: 'Borrar',
  })
  if (!yes) return
  if ((await attempt(async () => { await api.remove(game.id); return true }))) await refresh()
}
</script>

<template>
  <section class="history">
    <div class="row head">
      <h1>Historial</h1>
      <button class="go" @click="$emit('again')">Partida nueva</button>
    </div>
    <div v-if="ranking.length" class="rank">
      <h2>Bingos ganados</h2>
      <div v-for="[name, count] in ranking" :key="name">
        <span>{{ name }}</span><i :style="{ width: (count / ranking[0]![1]) * 100 + '%' }">{{ count }}</i>
      </div>
    </div>
    <div class="list">
      <p v-if="!games.length">
        Todavía no hay partidas. Cuando empecéis la primera, aparecerá aquí con sus ganadores.
      </p>
      <details v-for="game in games" :key="game.id">
        <summary>
          <b>{{ title(game) }}</b>
          <span>{{ date.format(game.start) }} · {{ game.drawn.length }} {{ game.drawn.length === 1 ? 'bola' : 'bolas' }}</span>
        </summary>
        <div>
          <p><strong>Línea:</strong> {{ lineText(game) }}</p>
          <p><strong>Cartones:</strong> {{ game.mode === 'app' ? `${game.cards.length} en pantalla` : 'de papel' }}</p>
          <p><strong>Bolas en orden:</strong> {{ game.drawn.join(', ') || 'ninguna' }}</p>
          <button v-if="game.end === null" @click="$emit('resume')">Seguir jugando</button>
          <button v-else @click="remove(game)">Borrar partida</button>
        </div>
      </details>
    </div>
  </section>
</template>

<style scoped>
.history { display: grid; gap: 18px; }
.head { justify-content: space-between; }
.rank { display: grid; gap: 8px; background: var(--deep); border-radius: 18px; padding: 18px; }
.rank div { display: grid; grid-template-columns: minmax(80px, 150px) minmax(0, 1fr); gap: 10px; align-items: center; }
.rank span { overflow-wrap: anywhere; font-weight: 700; }
.rank i { font: 400 17px/30px var(--display); background: var(--sun); color: var(--ink); border-radius: 8px; padding-left: 10px; min-width: 32px; }
.list { display: grid; gap: 10px; }
details { background: #fff; color: var(--ink); border-radius: 14px; padding: 4px 16px; }
summary { cursor: pointer; padding: 12px 0; min-height: 44px; overflow-wrap: anywhere; }
summary b { font: 400 20px/1.2 var(--display); }
summary span { display: block; font-size: 15px; }
details > div { display: grid; gap: 10px; padding: 4px 0 14px; overflow-wrap: anywhere; }
details button { justify-self: start; }
</style>
