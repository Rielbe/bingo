<script setup lang="ts">
import { nextTick, ref, useTemplateRef, watch } from 'vue'
import { pending } from '../dialog'

const dialog = useTemplateRef('dialog')
const text = ref('')

watch(pending, async (now) => {
  if (!now) return dialog.value?.close()
  text.value = now.question.names?.join(', ') ?? ''
  await nextTick()
  dialog.value?.showModal()
})

function accept() {
  const names = text.value.split(',').map((n) => n.trim()).filter(Boolean)
  pending.value?.answer(names)
}
</script>

<template>
  <dialog ref="dialog" aria-labelledby="dialog-title" @close="pending?.answer(null)">
    <form v-if="pending" @submit.prevent="accept">
      <h2 id="dialog-title">{{ pending.question.title }}</h2>
      <p>{{ pending.question.text }}</p>
      <input
        v-if="pending.question.names"
        v-model="text"
        maxlength="80"
        autocomplete="off"
        placeholder="Nombre (opcional)"
        aria-label="Nombre de quien ha cantado, opcional"
      />
      <div class="row">
        <button>{{ pending.question.ok }}</button>
        <button type="button" class="cancel" @click="pending.answer(null)">
          {{ pending.question.cancel ?? 'Cancelar' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
dialog {
  border: 0;
  border-radius: 18px;
  padding: 22px;
  width: min(420px, calc(100vw - 32px));
  background: #fff;
  color: var(--ink);
}
dialog::backdrop { background: #2a0410b0; }
form { display: grid; gap: 14px; }
input { border: 2px solid var(--red); }
.cancel { background: var(--soft); color: var(--ink); }
</style>
