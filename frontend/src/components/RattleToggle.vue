<script setup lang="ts">
import { rattle } from '../rattle'
</script>

<template>
  <button type="button" :aria-pressed="rattle.on" @click="rattle.on = !rattle.on">
    {{ rattle.on ? 'Sonido bombo: sí' : 'Sonido bombo: no' }}
  </button>
</template>
