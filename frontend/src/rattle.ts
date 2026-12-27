import { remembered } from './storage'

/** Whether the drum is heard, apart from the voice. */
export const rattle = remembered('bingo.rattle', { on: true })

const VARIANTS = 16
const KNOCK_SECONDS = 0.06
/** Below the voice, which is played at full volume. */
const VOLUME = 0.6
/** Of its loudest touch, below the knock at the end. */
const ROLL_VOLUME = 0.4
/** Hertz above which the rolling is muffled. */
const ROLL_TONE = 4500

let context: AudioContext | undefined
let output: AudioNode
let knocks: AudioBuffer[] = []

/** Call it during a tap: browsers keep the sound blocked until then. */
export function unlockRattle() {
  if (!context) {
    context = new AudioContext()
    // Keeps many knocks at once from clipping.
    output = new DynamicsCompressorNode(context, { threshold: -12, ratio: 8, attack: 0.001, release: 0.08 })
    output.connect(context.destination)
    knocks = Array.from({ length: VARIANTS }, () => makeKnock(context!))
  }
  if (context.state !== 'running') context.resume().catch(() => {})
}

/** One ball hitting something, with a strength from 0 to 1, some seconds from now.
 * Returns the sound, if there is any, to be able to stop it. */
export function knock(strength: number, delay: number) {
  // While suspended the clock stands still, and the knocks would pile up.
  if (!rattle.on || context?.state !== 'running') return
  const source = new AudioBufferSourceNode(context, {
    buffer: knocks[Math.floor(Math.random() * VARIANTS)]!,
    playbackRate: 0.88 + Math.random() * 0.24,
  })
  // Soft touches are duller, not just quieter.
  const tone = new BiquadFilterNode(context, { type: 'lowpass', Q: 0.5, frequency: 2500 + strength * 10000 })
  source.connect(tone).connect(new GainNode(context, { gain: strength * VOLUME })).connect(output)
  source.start(context.currentTime + delay)
  return source
}

/** A ball rolling some seconds from now, until it knocks against the end.
 * Returns how to silence it if it is cut short. */
export function roll(delay: number, seconds: number) {
  if (!rattle.on || context?.state !== 'running') return () => {}
  const { currentTime } = context
  const source = new AudioBufferSourceNode(context, { buffer: makeRoll(context, seconds) })
  // Duller than the knocks, like any soft touch.
  const tone = new BiquadFilterNode(context, { type: 'lowpass', Q: 0.5, frequency: ROLL_TONE })
  source.connect(tone).connect(output)
  source.start(currentTime + delay)
  const end = knock(1, delay + seconds)
  return () => {
    // Too close to the end is not cut short: let the knock be heard.
    if (context!.currentTime > currentTime + delay + seconds - 0.1) return
    source.stop()
    end?.stop()
  }
}

/** How a solid tile rings: pitches unrelated to each other that die at once,
 * so it is heard as a clack and not as a note. */
const RINGS = [
  { pitch: 950, volume: 0.35, decay: 0.0035 },
  { pitch: 2700, volume: 0.8, decay: 0.004 },
  { pitch: 4150, volume: 0.7, decay: 0.003 },
  { pitch: 6300, volume: 0.45, decay: 0.002 },
  { pitch: 8900, volume: 0.25, decay: 0.0012 },
]

/** A hard, dry clack, like two mahjong tiles. */
function makeKnock({ sampleRate }: AudioContext) {
  const buffer = new AudioBuffer({ length: KNOCK_SECONDS * sampleRate, sampleRate })
  const samples = buffer.getChannelData(0)
  clack(samples, sampleRate, 0, 1)
  // Tiles often touch twice, with another edge.
  if (Math.random() < 0.5) clack(samples, sampleRate, 0.004 + Math.random() * 0.01, 0.25 + Math.random() * 0.3)
  const peak = samples.reduce((max, sample) => Math.max(max, Math.abs(sample)), 0)
  for (let i = 0; i < samples.length; i++) samples[i]! /= peak
  return buffer
}

/** Average seconds between touches, at the top of the chute and at the end.
 * Much closer together they blur into a hiss, like blowing on a microphone. */
const SLOW_TOUCHES = 0.022
const FAST_TOUCHES = 0.012

/** A quick run of small clacks. Each one has its own pitch, strength and wait:
 * alike and evenly spaced, they sound like a throat. */
function makeRoll({ sampleRate }: AudioContext, seconds: number) {
  const buffer = new AudioBuffer({ length: Math.ceil(seconds * sampleRate), sampleRate })
  const samples = buffer.getChannelData(0)
  for (let t = 0; t < seconds; ) {
    const part = t / seconds
    // Mostly light touches, louder as it goes down.
    clack(samples, sampleRate, t, (0.15 + 0.85 * Math.random() ** 2) * (0.6 + 0.4 * part))
    t += (SLOW_TOUCHES + (FAST_TOUCHES - SLOW_TOUCHES) * part) * (0.2 + Math.random() * 1.6)
  }
  let peak = 0
  for (let i = 0; i < samples.length; i++) {
    // Without a click if a touch is cut at the end.
    samples[i]! *= Math.min(1, (seconds - i / sampleRate) / 0.005)
    peak = Math.max(peak, Math.abs(samples[i]!))
  }
  for (let i = 0; i < samples.length; i++) samples[i]! *= ROLL_VOLUME / peak
  return buffer
}

function clack(samples: Float32Array, sampleRate: number, at: number, volume: number) {
  const rings = RINGS.map((ring) => ({
    pitch: ring.pitch * (0.85 + Math.random() * 0.3),
    volume: ring.volume * (0.5 + Math.random() * 0.5),
    decay: ring.decay,
    phase: Math.random() * 2 * Math.PI,
  }))
  const end = Math.min(samples.length, (at + KNOCK_SECONDS) * sampleRate)
  for (let i = Math.ceil(at * sampleRate); i < end; i++) {
    const t = i / sampleRate - at
    // The scrape of the contact, and a faint echo of the box around it.
    let sample = (Math.random() * 2 - 1) * (0.7 * Math.exp(-t / 0.0007) + 0.04 * Math.exp(-t / 0.012))
    for (const ring of rings) {
      if (t > 8 * ring.decay) continue // No longer heard.
      sample += Math.sin(2 * Math.PI * ring.pitch * t + ring.phase) * ring.volume * Math.exp(-t / ring.decay)
    }
    samples[i]! += sample * volume * Math.min(1, t / 0.0001)
  }
}
