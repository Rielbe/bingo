<script setup lang="ts">
import { onUnmounted, shallowRef, watch } from 'vue'
import { knock, roll } from '../rattle'

/** rest: still, or stopping if it was turning. spin: turning. out: `ball` leaves through the hatch. */
const props = defineProps<{
  phase: 'rest' | 'spin' | 'out'
  /** How long the current phase lasts. */
  seconds: number
  /** Numbers still inside. */
  numbers: number[]
  ball?: number
}>()

const YELLOW = '#ffd23f'
const COLORS = [YELLOW, '#ff7a59', '#7fd1e8', '#ffffff', '#ffa3b8']
const CX = 200
const CY = 160
const RADIUS = 140
/** Small enough for all 90 to fit and still tumble. */
const BALL = 11
/** Once out, the ball grows to be readable. */
const OUT_SCALE = 21 / BALL
const GRAVITY = 4500
const STEP = 1 / 240
/** Radians per second. */
const FULL_SPEED = 6.5
const SLOW_SPEED = 1.2
/** Seconds for the drum and the balls to settle when it stops. */
const STOP_SECONDS = 2
/** Speeds at which a hit starts to be heard and at which it is loudest. Balls
 * lying on each other always hit a little. */
const SOFT_HIT = 200
const HARD_HIT = 800
/** When the ball reaches the chute, to roll down it until the end. */
const LANDING = 0.5
/** Where the ball goes when it leaves, after its place in the drum. It ends on
 * the tray, where the big ball in GameView starts growing. */
const WAY_OUT = [
  { at: 0.25, x: CX, y: 288 },
  { at: LANDING, x: CX, y: 341 },
  { at: 1, x: 306, y: 362 },
]

interface Ball { n: number; color: string; x: number; y: number; vx: number; vy: number; turn: number; scale: number }

const balls: Ball[] = [...props.numbers]
  .sort(() => Math.random() - 0.5)
  .map((n, i) => ({
    n,
    color: COLORS[i % COLORS.length]!,
    x: CX - 99 + (i % 10) * 22,
    y: CY - 88 + Math.floor(i / 10) * 22,
    vx: Math.random() * 40 - 20,
    vy: 0,
    turn: Math.random() * 60 - 30,
    scale: 1,
  }))
let speed = 0
let angle = 0
/** Fastest hit since the last knock, and steps left until the next one. */
let hardest = 0
let untilKnock = 0
let leaving: { ball: Ball; x: number; y: number; turn: number } | undefined

function step(target: number) {
  speed += (target - speed) * 5 * STEP
  angle += speed * STEP
  const inside = balls.filter((b) => b !== leaving?.ball)
  for (const b of inside) {
    b.vy += GRAVITY * STEP
    b.x += b.vx * STEP
    b.y += b.vy * STEP
  }
  for (let i = 0; i < inside.length; i++) {
    for (let j = i + 1; j < inside.length; j++) collide(inside[i]!, inside[j]!)
  }
  for (const b of inside) hitWall(b)
}

function collide(a: Ball, b: Ball) {
  const dx = b.x - a.x
  const dy = b.y - a.y
  if (dx * dx + dy * dy >= 4 * BALL * BALL) return
  const distance = Math.hypot(dx, dy) || 0.01
  const overlap = 2 * BALL - distance
  const nx = dx / distance
  const ny = dy / distance
  a.x -= (nx * overlap) / 2
  a.y -= (ny * overlap) / 2
  b.x += (nx * overlap) / 2
  b.y += (ny * overlap) / 2
  const closing = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
  if (closing <= 0) return
  hardest = Math.max(hardest, closing)
  const push = closing * 0.75
  a.vx -= push * nx
  a.vy -= push * ny
  b.vx += push * nx
  b.vy += push * ny
}

/** Keeps the ball inside and lets the turning wall drag it along. */
function hitWall(b: Ball) {
  const dx = b.x - CX
  const dy = b.y - CY
  const distance = Math.hypot(dx, dy)
  const limit = RADIUS - BALL - 4
  if (distance <= limit) return
  const nx = dx / distance
  const ny = dy / distance
  b.x = CX + nx * limit
  b.y = CY + ny * limit
  const outward = Math.max(0, b.vx * nx + b.vy * ny)
  hardest = Math.max(hardest, outward)
  const along = b.vy * nx - b.vx * ny
  const drag = (speed * RADIUS - along) * 0.04
  b.vx -= outward * 1.4 * nx + drag * ny
  b.vy -= outward * 1.4 * ny - drag * nx
  b.turn += ((speed * 180) / Math.PI) * STEP
}

/** Plays the hardest of the latest hits. There are too many to play them all,
 * and evenly spaced they would buzz. */
function rattle(delay: number) {
  if (--untilKnock > 0) return
  if (hardest > SOFT_HIT) {
    const strength = Math.min(1, 0.12 + ((hardest - SOFT_HIT) / (HARD_HIT - SOFT_HIT)) ** 1.3)
    knock(strength * Math.min(1, (2 * speed) / FULL_SPEED), delay)
  }
  hardest = 0
  // Mostly close together, with some gaps: 2 to 20 steps.
  untilKnock = 2 + Math.floor(Math.random() ** 2 * 19)
}

/** A yellow ball, like the big one, takes the drawn number. */
function chooseLeaving() {
  if (props.ball === undefined || !balls.length) return
  const toHatch = (b: Ball) => Math.hypot(b.x - CX, b.y - CY - RADIUS)
  const chosen = balls.filter((b) => b.color === YELLOW).sort((a, b) => toHatch(a) - toHatch(b))[0]!
  const same = balls.find((b) => b.n === props.ball)
  if (same) same.n = chosen.n
  chosen.n = props.ball
  leaving = { ball: chosen, x: chosen.x, y: chosen.y, turn: chosen.turn % 360 }
}

function moveLeaving(progress: number) {
  if (!leaving) return
  let from = { at: 0, x: leaving.x, y: leaving.y }
  for (const to of WAY_OUT) {
    if (progress <= to.at) {
      const part = (progress - from.at) / (to.at - from.at)
      leaving.ball.x = from.x + (to.x - from.x) * part
      leaving.ball.y = from.y + (to.y - from.y) * part
      break
    }
    from = to
  }
  // Grows between the hatch and the chute.
  leaving.ball.scale = 1 + (OUT_SCALE - 1) * Math.min(1, Math.max(0, progress - 0.25) / 0.25)
  // Rolls to the right and stops upright.
  leaving.ball.turn = leaving.turn + (360 - leaving.turn) * progress
}

const snapshot = () => ({ angle: (angle * 180) / Math.PI, balls: balls.map((b) => ({ ...b })) })

for (let i = 0; i < 2 / STEP; i++) step(0)
const frame = shallowRef(snapshot())

let request = 0
let silenceRoll = () => {}
watch(
  () => props.phase,
  (phase) => {
    cancelAnimationFrame(request)
    if (phase === 'rest' && speed < 0.1) return
    if (phase === 'out') {
      chooseLeaving()
      silenceRoll = roll(props.seconds * LANDING, props.seconds * (1 - LANDING))
    }
    const start = performance.now()
    let before = start
    let owed = 0
    const draw = (now: number) => {
      const progress = Math.max(0, now - start) / 1000 / props.seconds
      // After a pause, such as a hidden tab, do not try to catch up.
      owed += Math.min(0.05, Math.max(0, now - before) / 1000)
      before = now
      const target = phase !== 'spin' ? 0 : progress < 0.8 ? FULL_SPEED : SLOW_SPEED
      for (let delay = 0; owed >= STEP; owed -= STEP, delay += STEP) {
        step(target)
        rattle(delay)
      }
      if (phase === 'out') moveLeaving(Math.min(1, progress))
      frame.value = snapshot()
      if (phase === 'rest' && now - start > STOP_SECONDS * 1000) return
      request = requestAnimationFrame(draw)
    }
    request = requestAnimationFrame(draw)
  },
  { immediate: true },
)
onUnmounted(() => {
  cancelAnimationFrame(request)
  silenceRoll()
})
</script>

<template>
  <svg viewBox="0 0 400 400" aria-hidden="true">
    <path d="M200 160L84 384M200 160L316 384" stroke="#e09a12" stroke-width="14" stroke-linecap="round" />
    <rect x="56" y="380" width="288" height="16" rx="8" fill="#e09a12" />
    <circle :cx="CX" :cy="CY" :r="RADIUS" fill="#7a0820" />
    <path d="M178 366L214 366L290 384H334V352" fill="none" stroke="#ffe9a6" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" />
    <g v-for="(b, i) in frame.balls" :key="i" :transform="`translate(${b.x} ${b.y}) rotate(${b.turn}) scale(${b.scale})`">
      <circle :r="BALL" :fill="b.color" />
      <circle r="8.5" fill="#fff" />
      <text y="3.7" text-anchor="middle">{{ b.n }}</text>
    </g>
    <path d="M168 290H232L224 318H176Z" fill="#e09a12" />
    <g :transform="`translate(${CX} ${CY}) rotate(${frame.angle})`" fill="none" stroke="#ffe9a6">
      <circle :r="RADIUS" stroke-width="9" />
      <circle r="78" stroke-width="3" />
      <path v-for="a in [0, 45, 90, 135]" :key="a" :transform="`rotate(${a})`" :d="`M${-RADIUS} 0H${RADIUS}`" stroke-width="3" />
      <path d="M0 0H62" stroke="#ffd23f" stroke-width="12" stroke-linecap="round" />
      <circle r="15" fill="#ffd23f" stroke="none" />
      <circle cx="62" r="14" fill="#fff" stroke="none" />
    </g>
  </svg>
</template>

<style scoped>
svg { width: 100%; display: block; }
text { font: 10.5px var(--display); fill: var(--ink); }
</style>
