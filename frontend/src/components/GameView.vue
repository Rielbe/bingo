<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { api, type Game, type Turn } from '../api'
import { ask } from '../dialog'
import { play, prizeText } from '../games'
import { hush, say, settings, voiceNote } from '../speech'
import BingoCard from './BingoCard.vue'
import VoiceSettings from './VoiceSettings.vue'
import VoiceToggle from './VoiceToggle.vue'

const props = defineProps<{ game: Game }>()
defineEmits<{ again: [] }>()

const over = computed(() => props.game.end !== null)
const paper = computed(() => props.game.mode === 'paper')
const drawn = computed(() => new Set(props.game.drawn))
const last = computed(() => props.game.drawn.at(-1))
const previous = computed(() => props.game.drawn.slice(-6, -1).reverse())
const message = computed(() => {
  const { game } = props
  if (game.bingo) return `¡${prizeText('Bingo', game, game.bingo)}!`
  if (over.value) return 'Partida terminada sin bingo'
  return game.line ? prizeText('Línea', game, game.line) : ''
})
const undoLabel = computed(() => {
  const { game } = props
  if (over.value) return 'Deshacer final'
  const lineIsLast = paper.value && game.line && game.line_at === game.drawn.length
  return lineIsLast ? 'Deshacer línea' : 'Deshacer bola'
})

const busy = ref(false)
/** Changes with every new ball to replay the animation. */
const pop = ref(0)

async function act(call: () => Promise<Turn>) {
  if (busy.value) return
  busy.value = true
  const turn = await play(call)
  busy.value = false
  return turn
}

async function drawBall() {
  const turn = await act(() => api.draw(props.game.id))
  if (turn) pop.value++
  return turn
}

/* Automatic mode: waits the chosen seconds and for the voice to finish. */
const auto = ref(0)
let run = 0

function stopAuto() {
  run++
  auto.value = 0
}

async function runAuto() {
  const mine = ++run
  while (mine === run) {
    const pause = new Promise((resolve) => setTimeout(resolve, auto.value * 1000))
    const turn = await drawBall()
    if (mine !== run) {
      if (turn && !unmounted) void say(turn.say)
      return
    }
    const prize = turn && turn.say.length > 1
    if (!turn || prize || turn.game.end !== null || turn.game.drawn.length >= 90) stopAuto()
    if (turn) await Promise.all([say(turn.say), pause])
  }
}

async function onDraw() {
  if (auto.value) return runAuto()
  const turn = await drawBall()
  if (turn) await say(turn.say)
}

let unmounted = false
onUnmounted(() => {
  unmounted = true
  stopAuto()
  hush()
})
watch(() => props.game.id, stopAuto)

async function claim(kind: 'line' | 'bingo') {
  stopAuto()
  const names = await ask({
    title: kind === 'line' ? '¿Quién ha cantado línea?' : '¿Quién ha cantado bingo?',
    text: 'Si han sido varios, sepáralos con comas.',
    ok: kind === 'line' ? '¡Línea!' : '¡Bingo!',
    names: (kind === 'line' && props.game.line) || [],
  })
  if (!names) return
  const turn = await act(() => api.claim(props.game.id, kind, names))
  if (turn) await say(turn.say)
}

async function undo() {
  stopAuto()
  hush()
  await act(() => api.undo(props.game.id))
}

async function finish() {
  stopAuto()
  const yes = await ask({
    title: '¿Terminar la partida?',
    text: 'Se guardará en el historial sin ganador de bingo.',
    ok: 'Terminar',
    cancel: 'Seguir jugando',
  })
  if (yes) await act(() => api.finish(props.game.id))
}
</script>

<template>
  <section class="game">
    <div class="caller">
      <div aria-live="assertive">
        <div :key="pop" class="ball" :class="{ pop: pop }">{{ last }}</div>
      </div>
      <div class="last" aria-label="Bolas anteriores">
        <i v-for="n in previous" :key="n">{{ n }}</i>
      </div>
      <p>{{ game.drawn.length ? `${game.drawn.length} de 90 bolas` : 'El bombo está lleno: 90 bolas' }}</p>
      <p v-if="message" class="message" role="status">{{ message }}</p>
      <button v-if="over" class="go" @click="$emit('again')">Partida nueva</button>
      <button v-else class="go" :disabled="busy || game.drawn.length >= 90" @click="onDraw">Sacar bola</button>
      <div v-if="!over && paper" class="row">
        <button :disabled="!last" @click="claim('line')">{{ game.line ? 'Corregir línea' : 'Cantar línea' }}</button>
        <button :disabled="!last" @click="claim('bingo')">Cantar bingo</button>
      </div>
      <label v-if="!over">
        Automático
        <select v-model.number="auto" :disabled="game.drawn.length >= 90" @change="auto ? runAuto() : stopAuto()">
          <option :value="0">No</option>
          <option :value="3">Cada 3 s</option>
          <option :value="5">Cada 5 s</option>
          <option :value="8">Cada 8 s</option>
        </select>
      </label>
      <div class="row">
        <VoiceToggle />
        <button :disabled="busy || (!over && !last)" @click="undo">{{ undoLabel }}</button>
        <button v-if="!over" @click="finish">Terminar</button>
      </div>
      <p v-if="voiceNote" role="status">{{ voiceNote }}</p>
      <details v-if="settings.on">
        <summary>Ajustes de voz</summary>
        <VoiceSettings />
      </details>
    </div>
    <div class="board" aria-label="Tablero de números">
      <span v-for="n in 90" :key="n" :class="{ on: drawn.has(n), now: n === last }">{{ n }}</span>
    </div>
    <div v-if="game.cards.length" class="cards">
      <BingoCard v-for="(cells, i) in game.cards" :key="i" :number="i + 1" :cells="cells" :drawn="drawn" />
    </div>
  </section>
</template>

<style scoped>
.game {
  display: grid;
  grid-template-columns: minmax(260px, 360px) minmax(0, 1fr);
  gap: clamp(16px, 3vw, 40px);
  align-items: start;
}
.caller { display: grid; gap: 14px; justify-items: center; text-align: center; }
.ball {
  width: min(58vw, 250px);
  aspect-ratio: 1;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: var(--ink);
  background:
    radial-gradient(circle at 50% 50%, #fff 0 47%, transparent 47.5%),
    radial-gradient(circle at 34% 26%, #ffe88f, #ffd23f 45%, #e09a12);
  font: 400 clamp(76px, 22vw, 104px)/1 var(--display);
  box-shadow: 0 14px 0 -4px var(--deep);
}
.ball.pop { animation: pop 0.45s cubic-bezier(0.2, 1.5, 0.4, 1); }
@keyframes pop { from { transform: translateY(-60px) rotate(-140deg) scale(0.4); } }
.last { display: flex; gap: 6px; min-height: 38px; justify-content: center; }
.last i { font: 400 16px/38px var(--display); width: 38px; border-radius: 50%; background: #fff; color: var(--ink); }
.caller .go { width: 100%; }
.caller .row { justify-content: center; }
.caller > label { display: flex; gap: 8px; align-items: center; font-weight: 700; width: 100%; }
.caller > label select { flex: 1; }
details { width: 100%; }
summary { cursor: pointer; font-weight: 700; padding: 10px 0; min-height: 44px; }
.message {
  background: var(--sun);
  color: var(--ink);
  border-radius: 12px;
  padding: 10px 16px;
  width: 100%;
  font: 400 22px/1.2 var(--display);
  overflow-wrap: anywhere;
}
.board {
  background: var(--deep);
  border-radius: 18px;
  padding: clamp(8px, 1.5vw, 16px);
  display: grid;
  grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: 4px;
}
.board span {
  aspect-ratio: 1;
  max-height: 52px;
  width: 100%;
  max-width: 52px;
  justify-self: center;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: #e9b3ba;
  font: 400 clamp(14px, 2vw, 20px)/1 var(--display);
}
.board .on { background: #fff; color: var(--ink); }
.board .now { background: var(--sun); }
.cards {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr));
  gap: 16px;
}
@media (max-width: 640px) {
  .game { grid-template-columns: minmax(0, 1fr); }
  .ball { width: 170px; font-size: 72px; }
}
</style>
