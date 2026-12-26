import { computed, ref } from 'vue'
import { api, type Game, type Turn } from './api'

export const games = ref<Game[]>([])
export const loaded = ref(false)
export const error = ref('')

/** The unfinished game; the server guarantees there is at most one. */
export const openGame = computed(() => games.value.find((g) => g.end === null))

/** Runs a call and shows the error if it fails. */
export async function attempt<T>(call: () => Promise<T>): Promise<T | undefined> {
  try {
    const result = await call()
    error.value = ''
    return result
  } catch (e) {
    error.value = (e as Error).message
    return undefined
  }
}

export async function refresh() {
  const list = await attempt(api.games)
  if (!list) return
  games.value = list
  loaded.value = true
}

/** Like attempt, and also stores the game returned by the server. */
export async function play(call: () => Promise<Turn>): Promise<Turn | undefined> {
  const turn = await attempt(call)
  if (!turn) {
    // Another screen may have changed the game.
    const reason = error.value
    await refresh()
    error.value = reason
    return undefined
  }
  const i = games.value.findIndex((g) => g.id === turn.game.id)
  if (i >= 0) games.value[i] = turn.game
  else await refresh()
  return turn
}

export function joinNames(names: string[]) {
  return names.length < 2 ? names.join('') : names.slice(0, -1).join(', ') + ' y ' + names.at(-1)
}

export function prizeText(kind: string, game: Game, names: string[]) {
  if (!names.length) return kind
  return kind + (game.mode === 'app' ? ': ' : ' de ') + joinNames(names)
}
