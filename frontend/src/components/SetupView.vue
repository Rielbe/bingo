<script setup lang="ts">
import { ref } from 'vue'
import { api, type Mode } from '../api'
import { play } from '../games'
import { settings, voiceNote } from '../speech'
import { remembered } from '../storage'
import DrumArt from './DrumArt.vue'
import RattleToggle from './RattleToggle.vue'
import VoiceSettings from './VoiceSettings.vue'
import VoiceToggle from './VoiceToggle.vue'

const draft = remembered<{ mode: Mode; n: number }>('bingo.setup', { mode: 'paper', n: 6 })
const busy = ref(false)

async function start() {
  busy.value = true
  await play(() => api.create(draft.mode, draft.mode === 'app' ? draft.n : 0))
  busy.value = false
  scrollTo(0, 0)
}
</script>

<template>
  <section class="setup">
    <DrumArt />
    <div>
      <h1>¿Cómo jugáis?</h1>
      <form autocomplete="off" @submit.prevent="start">
        <fieldset>
          <legend>Cartones</legend>
          <label>
            <input v-model="draft.mode" type="radio" value="paper" />De papel
            <span>Usáis los vuestros; la app saca las bolas</span>
          </label>
          <label>
            <input v-model="draft.mode" type="radio" value="app" />En pantalla
            <span>La app reparte cartones numerados y los marca sola</span>
          </label>
        </fieldset>
        <label v-if="draft.mode === 'app'" class="count">
          ¿Cuántos cartones?
          <input v-model.number="draft.n" type="number" min="1" max="60" step="1" inputmode="numeric" required />
        </label>
        <div class="toggles">
          <VoiceToggle />
          <RattleToggle />
        </div>
        <VoiceSettings v-if="settings.on" />
        <p v-if="voiceNote" role="status">{{ voiceNote }}</p>
        <button class="go" :disabled="busy">Empezar partida nueva</button>
      </form>
    </div>
  </section>
</template>

<style scoped>
.setup {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: clamp(20px, 4vw, 56px);
  align-items: center;
}
.toggles { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
form { display: grid; gap: 18px; margin-top: 18px; }
.count { display: grid; grid-template-columns: minmax(0, 1fr) 110px; gap: 12px; align-items: center; font-weight: 800; }
fieldset { border: 0; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
legend { font-weight: 800; padding: 0 0 6px; }
fieldset label {
  position: relative;
  background: var(--deep);
  border-radius: 12px;
  padding: 10px 14px;
  cursor: pointer;
  font-weight: 800;
  line-height: 1.3;
}
fieldset span { display: block; font-weight: 400; font-size: 14px; }
fieldset input { position: absolute; opacity: 0; width: 1px; min-height: 0; padding: 0; }
fieldset label:has(:checked) { background: #fff; color: var(--ink); }
fieldset label:has(:focus-visible) { outline: 3px solid var(--sun); outline-offset: 2px; }
@media (max-width: 640px) { .setup { grid-template-columns: minmax(0, 1fr); } }
@media (min-width: 641px) and (min-height: 540px) {
  .setup { flex: 1; }
  .setup > svg { max-height: calc(100dvh - 100px); }
}
@media (min-width: 641px) and (min-height: 540px) and (max-height: 760px) {
  form { gap: 10px; margin-top: 10px; }
  h1 { font-size: 36px; }
  .go { min-height: 50px; }
}
</style>
