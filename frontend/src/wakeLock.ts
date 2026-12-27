import { onUnmounted, watch } from 'vue'

/** Keeps the screen on while `wanted` holds. Does nothing where the browser
 * does not allow it, such as outside of localhost or HTTPS. */
export function keepScreenOn(wanted: () => boolean) {
  let lock: WakeLockSentinel | undefined
  let asking = false
  let unmounted = false
  const needed = () => !unmounted && wanted() && document.visibilityState === 'visible'

  async function update() {
    if (asking) return // It checks again once it has the answer.
    if (!needed()) {
      void lock?.release()
      lock = undefined
      return
    }
    if (!('wakeLock' in navigator) || (lock && !lock.released)) return
    asking = true
    try {
      lock = await navigator.wakeLock.request('screen')
    } catch {
      return // Refused, for example with a low battery.
    } finally {
      asking = false
    }
    if (!needed()) void update()
  }

  watch(wanted, update, { immediate: true })
  // The browser drops the lock whenever the page is hidden.
  document.addEventListener('visibilitychange', update)
  onUnmounted(() => {
    unmounted = true
    document.removeEventListener('visibilitychange', update)
    void update()
  })
}
