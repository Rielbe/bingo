<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { api, type Recording } from '../api'
import { ask } from '../dialog'
import { attempt, error } from '../games'
import { canRecord, openMicrophone, startTake, type Take } from '../recorder'
import { hush, playUrl, refreshVoices, settings } from '../speech'

const emit = defineEmits<{ done: [] }>()

const clips = [...Array.from({ length: 90 }, (_, i) => String(i + 1)), 'line', 'bingo']
const label = (clip: string) => ({ line: 'Línea', bingo: 'Bingo' })[clip] ?? clip

const recordings = ref<Recording[]>([])
const voice = ref<Recording>()
const name = ref('')
void attempt(async () => (recordings.value = await api.recordings()))

const current = ref('1')
const recorded = computed(() => new Set(voice.value?.clips))
const hint = computed(() => {
  if (current.value === 'line') return 'Di «¡Línea!»'
  if (current.value === 'bingo') return 'Di «¡Bingo!»'
  return current.value.length > 1
    ? `Di el número y luego sus cifras: «${current.value}; ${[...current.value].join(', ')}»`
    : `Di «número ${current.value}»`
})

/** First clip still missing after this one, going round to the start. */
function nextMissing(after: string) {
  const i = clips.indexOf(after) + 1
  return [...clips.slice(i), ...clips.slice(0, i)].find((c) => !recorded.value.has(c))
}

function open(recording: Recording) {
  voice.value = recording
  current.value = nextMissing('bingo') ?? '1'
}

async function create() {
  const recording = await attempt(() => api.createRecording(name.value))
  if (recording) open(recording)
}

async function remove(recording: Recording) {
  const yes = await ask({
    title: `¿Borrar la voz de ${recording.name}?`,
    text: 'Se perderán todas sus grabaciones y no se podrán recuperar.',
    ok: 'Borrar',
  })
  if (!yes) return
  await attempt(async () => {
    await api.deleteRecording(recording.id)
    recordings.value = recordings.value.filter((r) => r.id !== recording.id)
    await refreshVoices()
  })
}

let stream: MediaStream | undefined
let take: Take | undefined
const recording = ref(false)
/** Avoids handling a second tap while the first one is still in progress. */
const busy = ref(false)

async function begin() {
  hush()
  if (!stream?.active) stream = await openMicrophone()
  take = await startTake(stream)
  recording.value = true
}

function stop() {
  take?.discard()
  take = undefined
  recording.value = false
}

async function guarded(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  const ok = await attempt(async () => {
    await action()
    return true
  })
  if (!ok) stop()
  busy.value = false
}

const start = () => guarded(begin)

/** Saves the take and, if asked to, goes straight on to the next clip. */
const finish = (goOn: boolean) =>
  guarded(async () => {
    const clip = current.value
    const target = voice.value!
    const audio = await take!.finish()
    take = undefined
    recording.value = false
    await api.saveClip(target.id, clip, audio)
    if (!recorded.value.has(clip)) target.clips.push(clip)
    if (!goOn) return
    const next = nextMissing(clip)
    if (!next) return
    current.value = next
    await begin()
  })

function select(clip: string) {
  stop()
  error.value = ''
  current.value = clip
}

const listen = () => playUrl(api.clipUrl(voice.value!.id, current.value))

async function done() {
  const used = voice.value
  if (used?.clips.length) {
    await attempt(refreshVoices)
    settings.voice = used.id
  }
  emit('done')
}

onUnmounted(() => {
  stop()
  hush()
  stream?.getTracks().forEach((track) => track.stop())
})
</script>

<template>
  <section class="record">
    <template v-if="!voice">
      <h1>Grabar una voz</h1>
      <p>
        Alguien de la familia dice los 90 números, «línea» y «bingo», y la app los canta con su voz.
        Lo que falte por grabar y los nombres los dice la voz generada.
      </p>
      <p v-if="!canRecord" class="warning">
        El navegador solo deja usar el micrófono en el ordenador donde está instalada la app. Ábrela
        allí con la dirección http://localhost:8000.
      </p>
      <form v-else class="new" @submit.prevent="create">
        <label>¿De quién es la voz? <input v-model.trim="name" maxlength="40" required autocomplete="off" /></label>
        <button class="go">Empezar a grabar</button>
      </form>
      <div v-if="recordings.length" class="list">
        <h2>Voces grabadas</h2>
        <div v-for="r in recordings" :key="r.id" class="row">
          <span><b>{{ r.name }}</b> · {{ r.clips.length }} de {{ clips.length }}</span>
          <button v-if="canRecord" @click="open(r)">Seguir grabando</button>
          <button @click="remove(r)">Borrar</button>
        </div>
      </div>
      <button class="back" @click="done">Volver</button>
    </template>

    <template v-else>
      <h1>Voz de {{ voice.name }}</h1>
      <div class="take">
        <div class="clip" :class="{ live: recording }">{{ label(current) }}</div>
        <p>{{ hint }}</p>
        <p role="status">{{ recording ? '● Grabando…' : `${voice.clips.length} de ${clips.length} grabados` }}</p>
        <div v-if="recording" class="row">
          <button class="go" :disabled="busy" @click="finish(true)">Guardar y siguiente</button>
          <button :disabled="busy" @click="finish(false)">Guardar y parar</button>
          <button :disabled="busy" @click="stop">Descartar</button>
        </div>
        <div v-else class="row">
          <button class="go" :disabled="busy" @click="start">
            {{ recorded.has(current) ? 'Grabar otra vez' : 'Grabar' }}
          </button>
          <button v-if="recorded.has(current)" @click="listen">Escuchar</button>
        </div>
      </div>
      <div class="board" aria-label="Qué está grabado">
        <button
          v-for="clip in clips"
          :key="clip"
          :class="{ on: recorded.has(clip), now: clip === current, word: clip.length > 2 }"
          :aria-pressed="clip === current"
          :aria-label="`${label(clip)}, ${recorded.has(clip) ? 'grabado' : 'sin grabar'}`"
          :disabled="busy"
          @click="select(clip)"
        >
          {{ label(clip) }}
        </button>
      </div>
      <button class="back" :disabled="busy" @click="done">
        {{ voice.clips.length ? 'Terminar y usar esta voz' : 'Volver' }}
      </button>
    </template>
  </section>
</template>

<style scoped>
.record { display: grid; gap: 20px; max-width: 760px; margin: auto; }
.new { display: grid; gap: 14px; }
.new label { font-weight: 800; }
.warning { background: #fff; color: var(--ink); border-radius: 12px; padding: 10px 16px; font-weight: 700; }
.list { display: grid; gap: 10px; background: var(--deep); border-radius: 18px; padding: 18px; }
.list span { flex: 1 1 160px; overflow-wrap: anywhere; }
.list button { background: var(--red); }
.back { justify-self: start; }
.take { display: grid; gap: 12px; justify-items: center; text-align: center; }
.take .row { justify-content: center; min-height: 60px; }
.clip {
  min-width: 170px;
  height: 170px;
  padding: 0 28px;
  border-radius: 85px;
  display: grid;
  place-items: center;
  background: #fff;
  color: var(--ink);
  font: 400 72px/1 var(--display);
}
.clip.live { background: var(--sun); outline: 6px solid #fff; }
.board {
  background: var(--deep);
  border-radius: 18px;
  padding: 10px;
  display: grid;
  grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: 4px;
}
.board button {
  padding: 0;
  min-height: 34px;
  border-radius: 10px;
  color: #e9b3ba;
  font: 400 clamp(14px, 2vw, 18px)/1 var(--display);
}
.board .word { grid-column: span 5; }
.board .on { background: #fff; color: var(--ink); }
.board .now { background: var(--sun); color: var(--ink); }
</style>
