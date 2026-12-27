<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { api, type Game, type Turn } from '../api'
import { ask } from '../dialog'
import { play, prizeText } from '../games'
import { unlockRattle } from '../rattle'
import { hush, say, settings, unlockAudio, voiceNote } from '../speech'
import { keepScreenOn } from '../wakeLock'
import BallDrum from './BallDrum.vue'
import CardGrid from './CardGrid.vue'
import RattleToggle from './RattleToggle.vue'
import VoiceSettings from './VoiceSettings.vue'
import VoiceToggle from './VoiceToggle.vue'

const props = defineProps<{ game: Game }>()
defineEmits<{ again: [] }>()

const over = computed(() => props.game.end !== null)
const paper = computed(() => props.game.mode === 'paper')
const drawn = computed(() => new Set(props.game.drawn))
const last = computed(() => props.game.drawn.at(-1))
const message = computed(() => {
  const { game } = props
  if (game.bingo) return `¡${prizeText('Bingo', game, game.bingo)}!`
  if (over.value) return 'Partida terminada sin bingo'
  return game.line ? prizeText('Línea', game, game.line) : ''
})
const drawLabel = computed(() => (running.value ? 'Pausar' : auto.value ? 'Reanudar' : 'Sacar bola'))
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

/* Drawing a ball: the drum spins, the server picks the number and the ball
   comes out. Until it is out, neither the board nor the cards know it. */
const DRAW_SECONDS = 5
const SPIN_PART = 0.7
const OUT_PART = 0.2 // The rest is the `pop` animation.
const phase = ref<'rest' | 'spin' | 'out'>('rest')
const phaseSeconds = ref(0)
const coming = ref<number>()
/** The ball is still undecided, so the spin can be called off. */
const undecided = ref(false)
const locked = computed(() => busy.value && !undecided.value)
const left = computed(() => Array.from({ length: 90 }, (_, i) => i + 1).filter((n) => !drawn.value.has(n)))
const showDrum = computed(() => phase.value !== 'rest' || !last.value)
const previous = computed(() =>
  (phase.value === 'rest' ? props.game.drawn.slice(-6, -1) : props.game.drawn.slice(-5)).reverse(),
)

let endPhase = (_finished: boolean) => {}

/** Resolves to false if it is cut short. */
function runPhase(name: 'spin' | 'out', seconds: number) {
  phase.value = name
  phaseSeconds.value = seconds
  return new Promise<boolean>((resolve) => {
    const timer = setTimeout(resolve, seconds * 1000, true)
    endPhase = (finished) => {
      clearTimeout(timer)
      resolve(finished)
    }
  })
}

function callOffSpin() {
  if (undecided.value) endPhase(false)
}

let drawing: Promise<Turn | undefined> = Promise.resolve(undefined)

function drawBall() {
  if (busy.value) return Promise.resolve(undefined)
  return (drawing = spinAndDraw())
}

async function spinAndDraw() {
  busy.value = true
  unlockAudio()
  unlockRattle()
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  // In automatic mode, leave half of the interval for the voice.
  const seconds = auto.value ? Math.min(DRAW_SECONDS, auto.value / 2) : DRAW_SECONDS
  undecided.value = !still
  const spun = still || (await runPhase('spin', seconds * SPIN_PART))
  undecided.value = false
  const turn = spun
    ? await play(async () => {
        const result = await api.draw(props.game.id)
        coming.value = result.game.drawn.at(-1)
        if (!still && !unmounted) await runPhase('out', seconds * OUT_PART)
        return result
      })
    : undefined
  phase.value = 'rest'
  busy.value = false
  if (turn) pop.value++
  return turn
}

/* Automatic mode: waits the chosen seconds and for the voice to finish. */
const auto = ref(0)
/** false with an interval chosen: paused. */
const running = ref(false)
let run = 0

keepScreenOn(() => !over.value)

/** Keeps the interval, to resume later. A ball already drawn still comes out. */
function pauseAuto() {
  run++
  running.value = false
  callOffSpin()
}

function stopAuto() {
  run++
  running.value = false
  auto.value = 0
}

const stopsAuto = ({ say, game }: Turn) => say.length > 1 || game.end !== null || game.drawn.length >= 90

async function runAuto() {
  const mine = ++run
  running.value = true
  const interval = () => new Promise((resolve) => setTimeout(resolve, auto.value * 1000))
  if (busy.value) {
    // Switched on with a ball already on its way: the interval starts now.
    const pause = interval()
    const turn = await drawing
    if (mine !== run) return
    if (!turn || stopsAuto(turn)) return stopAuto()
    await Promise.all([say(turn.say), pause])
  }
  while (mine === run) {
    const pause = interval()
    const turn = await drawBall()
    if (mine !== run) {
      if (turn && !unmounted) void say(turn.say)
      return
    }
    if (!turn || stopsAuto(turn)) stopAuto()
    if (turn) await Promise.all([say(turn.say), pause])
  }
}

async function onDraw() {
  if (running.value) return pauseAuto()
  if (auto.value) return runAuto()
  const turn = await drawBall()
  if (turn && !unmounted) await say(turn.say)
}

let unmounted = false
onUnmounted(() => {
  unmounted = true
  stopAuto()
  endPhase(false)
  hush()
})
watch(() => props.game.id, stopAuto)

async function claim(kind: 'line' | 'bingo') {
  stopAuto()
  callOffSpin()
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
  callOffSpin()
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
  <section class="game" :class="{ dealt: game.cards.length }">
    <div class="caller">
      <div class="stage">
        <Transition name="drum">
          <BallDrum v-if="showDrum" class="drum" :phase="phase" :seconds="phaseSeconds" :numbers="left" :ball="coming" />
        </Transition>
        <div aria-live="assertive">
          <div :key="pop" class="ball" :class="{ pop: pop, away: showDrum }">{{ last }}</div>
        </div>
      </div>
      <div class="last" aria-label="Bolas anteriores">
        <i v-for="n in previous" :key="n">{{ n }}</i>
      </div>
      <p>{{ game.drawn.length ? `${game.drawn.length} de 90 bolas` : 'El bombo está lleno: 90 bolas' }}</p>
      <p v-if="message" class="message" role="status">{{ message }}</p>
      <button v-if="over" class="go" @click="$emit('again')">Partida nueva</button>
      <button v-else class="go" :disabled="(busy && !auto) || game.drawn.length >= 90" @click="onDraw">{{ drawLabel }}</button>
      <div v-if="!over && paper" class="row">
        <button :disabled="!last || locked" @click="claim('line')">{{ game.line ? 'Corregir línea' : 'Cantar línea' }}</button>
        <button :disabled="!last || locked" @click="claim('bingo')">Cantar bingo</button>
      </div>
      <label v-if="!over">
        Automático
        <select v-model.number="auto" :disabled="game.drawn.length >= 90" @change="auto ? runAuto() : stopAuto()">
          <option :value="0">No</option>
          <option :value="3">Cada 3 s</option>
          <option :value="5">Cada 5 s</option>
          <option :value="8">Cada 8 s</option>
          <option :value="10">Cada 10 s</option>
          <option :value="15">Cada 15 s</option>
        </select>
      </label>
      <div class="row">
        <VoiceToggle />
        <RattleToggle />
        <button :disabled="busy || (!over && !last)" @click="undo">{{ undoLabel }}</button>
        <button v-if="!over" :disabled="locked" @click="finish">Terminar</button>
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
    <CardGrid v-if="game.cards.length" class="cards" :cards="game.cards" :drawn="drawn" />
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
.stage { --ball: min(58vw, 250px); width: calc(var(--ball) * 1.2); aspect-ratio: 1; display: grid; place-items: center; }
.stage > * { grid-area: 1 / 1; }
.drum-leave-active { transition: opacity 0.3s; }
.drum-leave-to { opacity: 0; }
.ball {
  position: relative;
  width: var(--ball);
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
.ball.away { visibility: hidden; }
/* Grows from where the drum leaves the ball. */
.ball.pop { animation: pop 0.45s cubic-bezier(0.2, 1.3, 0.4, 1); }
@keyframes pop { from { transform: translate(31.8%, 48.6%) scale(0.126); } }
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
.cards { grid-column: 1 / -1; }
@media (max-width: 640px) {
  .game { grid-template-columns: minmax(0, 1fr); }
  .stage { --ball: 170px; }
  .ball { font-size: 72px; }
}
/* Fits the window: the ball, the board and the cards take the height left. */
@media (min-width: 641px) and (min-height: 540px) {
  .game {
    flex: 1;
    min-height: 0;
    grid-template-columns: max(310px, min(30vw, 46dvh)) minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr);
    align-items: stretch;
  }
  /* It only scrolls if the voice settings do not fit once open. */
  .caller { display: flex; flex-direction: column; align-items: center; padding: 5px; overflow-y: auto; }
  .caller > * { flex: none; }
  .caller > .stage { flex: 1 0 100px; width: 100%; aspect-ratio: auto; container-type: size; }
  .stage > * { --ball: calc(min(100cqw, 100cqh) / 1.2); }
  .drum { width: calc(var(--ball) * 1.2); }
  .ball { font-size: calc(var(--ball) * 0.41); }

  .board { container-type: size; grid-template-rows: repeat(9, minmax(0, 1fr)); }
  .board span {
    width: min(100%, (100cqh - 32px) / 9);
    max-width: none;
    max-height: none;
    align-self: center;
    font-size: max(14px, min(4cqw, 4.4cqh));
  }

  /* With cards, a low board of two tens per row leaves them more room. */
  .dealt { grid-template-rows: auto minmax(0, 1fr); row-gap: 10px; }
  .dealt .caller { grid-row: 1 / 3; }
  .dealt .cards { grid-column: 2; }
  .dealt .board {
    container-type: inline-size;
    grid-template: none / repeat(20, minmax(0, 1fr));
    gap: 3px;
    padding: 8px;
  }
  .dealt .board span { width: 100%; font-size: clamp(11px, 2.1cqw, 24px); }
}
@media (min-width: 641px) and (min-height: 540px) and (max-height: 760px) {
  .caller { gap: 6px; }
  .caller button, .caller select { min-height: 38px; padding-block: 4px; }
  .caller .go { min-height: 46px; }
  .caller .row { gap: 6px; }
  .last { min-height: 30px; }
  .last i { width: 30px; line-height: 30px; }
  .message { padding-block: 6px; font-size: 18px; }
  summary { min-height: 38px; padding: 6px 0; }
}
</style>
