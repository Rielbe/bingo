<script setup lang="ts">
import { settings } from '../speech'
</script>

<template>
  <button type="button" :aria-pressed="settings.on" @click="settings.on = !settings.on">
    {{ settings.on ? 'Voz: sí' : 'Voz: no' }}
  </button>
</template>
