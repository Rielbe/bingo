import { ref, watch } from 'vue'
import { api, type Voice } from './api'
import { remembered } from './storage'

export const settings = remembered('bingo.voice.v2', { on: true, voice: 'davefx', speed: 1 })
export const voices = ref<Voice[]>([])
/** Voice-related notice to show on screen. */
export const voiceNote = ref('')

// Always the same element: phones only allow sound from one that has
// already played after a tap.
const audio = new Audio()
let cancel = () => {}
// 20 ms of silence.
const SILENCE = 'data:audio/wav;base64,UklGRmQBAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YUABAAAA' + 'A'.repeat(426) + '=='

/** Call it during a tap when the voice will only speak some seconds later. */
export function unlockAudio() {
  if (audio.src) return
  audio.src = SILENCE
  audio.play().catch(() => {})
}

export function hush() {
  cancel()
  audio.pause()
  window.speechSynthesis?.cancel()
}

/** Says the phrases in a row. Resolves when done, hushed or failed. */
export async function say(phrases: string[]) {
  hush()
  if (!settings.on || !phrases.length) return
  let cancelled = false
  const stopped = new Promise<void>((resolve) => {
    cancel = () => {
      cancelled = true
      resolve()
    }
  })
  await Promise.race([stopped, speakAll()])

  async function speakAll() {
    for (const [i, phrase] of phrases.entries()) {
      if (cancelled) return
      try {
        await playClip(api.speechUrl(settings.voice, settings.speed, phrase))
      } catch {
        if (!cancelled) await browserSay(phrases.slice(i).join(' '))
        return
      }
    }
  }
}

/** Plays a single audio, silencing whatever was playing. */
export async function playUrl(url: string) {
  hush()
  try {
    await playClip(url)
  } catch {
    // Interrupted or not playable: there is nothing else to play.
  }
}

/** Reloads the list, moving to the first voice if the chosen one is gone. */
export async function refreshVoices() {
  voices.value = await api.voices()
  if (!voices.value.some((v) => v.id === settings.voice)) settings.voice = voices.value[0]!.id
}

function playClip(url: string) {
  return new Promise<void>((resolve, reject) => {
    audio.onended = () => resolve()
    audio.onerror = reject
    audio.src = url
    audio.play().catch(reject)
  })
}

/** Fallback for when the server cannot provide the audio. */
function browserSay(text: string) {
  return new Promise<void>((resolve) => {
    const voice = window.speechSynthesis?.getVoices().find((v) => /^es/i.test(v.lang))
    if (!voice) {
      if (!preparing.value) voiceNote.value = 'No se ha podido reproducir la voz.'
      return resolve()
    }
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.voice = voice
    utterance.lang = voice.lang
    utterance.onend = utterance.onerror = () => resolve()
    speechSynthesis.speak(utterance)
  })
}

export const preparing = ref(false)
let latest = 0

/** Downloads the chosen voice if needed and pre-generates the numbers. */
async function prepare() {
  const mine = ++latest
  voiceNote.value = ''
  preparing.value = settings.on
  if (!settings.on) return
  try {
    if (!voices.value.length) voices.value = await api.voices()
    if (mine !== latest) return
    const voice = voices.value.find((v) => v.id === settings.voice) ?? voices.value[0]!
    settings.voice = voice.id
    if (!voice.ready) voiceNote.value = 'Descargando la voz. Solo hace falta la primera vez.'
    await api.prepareVoice(voice.id, settings.speed)
    if (mine === latest) voiceNote.value = ''
    voices.value = await api.voices()
  } catch (error) {
    if (mine === latest) voiceNote.value = (error as Error).message
  } finally {
    if (mine === latest) preparing.value = false
  }
}

watch(
  () => [settings.on, settings.voice, settings.speed],
  () => {
    hush()
    void prepare()
  },
  { immediate: true },
)
