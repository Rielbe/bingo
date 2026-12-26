import { reactive, watch } from 'vue'

/** Reactive object remembered in this browser. */
export function remembered<T extends object>(key: string, defaults: T): T {
  let saved = {}
  try {
    saved = JSON.parse(localStorage.getItem(key) ?? '{}')
  } catch {
    // Unreadable data or blocked storage: fall back to the defaults.
  }
  const state = reactive({ ...defaults, ...saved }) as T
  watch(state, () => {
    try {
      localStorage.setItem(key, JSON.stringify(state))
    } catch {
      // Without storage, only the preference is lost.
    }
  })
  return state
}
