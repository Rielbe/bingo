<script setup lang="ts">
import { computed } from 'vue'
import { preparing, say, settings, voices } from '../speech'
import { view } from '../view'

const chosen = computed(() => voices.value.find((v) => v.id === settings.voice))
const groups = computed(() =>
  [
    { label: 'En este ordenador', voices: voices.value.filter((v) => !v.online && !v.recorded) },
    { label: 'Por internet (Microsoft)', voices: voices.value.filter((v) => v.online) },
    { label: 'Grabadas en casa', voices: voices.value.filter((v) => v.recorded) },
  ].filter((g) => g.voices.length),
)
</script>

<template>
  <div class="voice">
    <label>
      Voz
      <select v-model="settings.voice">
        <optgroup v-for="g in groups" :key="g.label" :label="g.label">
          <option v-for="v in g.voices" :key="v.id" :value="v.id">
            {{ v.label }}{{ v.ready ? '' : ` (descargar ${v.size_mb} MB)` }}
          </option>
        </optgroup>
      </select>
    </label>
    <label v-if="!chosen?.recorded">
      Velocidad
      <select v-model.number="settings.speed">
        <option :value="0.8">Lenta</option>
        <option :value="1">Normal</option>
        <option :value="1.2">Rápida</option>
      </select>
    </label>
    <p v-if="chosen?.online">Necesita internet. Microsoft recibe los números y los nombres que se dicen.</p>
    <button type="button" :disabled="preparing" @click="say(['45. 4, 5.', '¡Línea!'])">
      {{ preparing ? 'Preparando…' : 'Probar voz' }}
    </button>
    <button type="button" @click="view = 'record'">Grabar una voz</button>
  </div>
</template>

<style scoped>
.voice { display: grid; grid-template-columns: 3fr 2fr; gap: 10px; width: 100%; }
label { font-weight: 800; text-align: left; }
p { grid-column: 1 / -1; font-size: 14px; text-align: left; }
label:only-of-type { grid-column: 1 / -1; }
</style>
