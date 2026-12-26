import { shallowRef } from 'vue'

export interface Question {
  title: string
  text: string
  ok: string
  cancel?: string
  /** If set, asks for the winners' names, prefilled with these. */
  names?: string[]
}

export const pending = shallowRef<{
  question: Question
  answer: (names: string[] | null) => void
} | null>(null)

/** Resolves to null if cancelled; otherwise the names typed (may be []). */
export function ask(question: Question): Promise<string[] | null> {
  return new Promise((resolve) => {
    pending.value = {
      question,
      answer(names) {
        pending.value = null
        resolve(names)
      },
    }
  })
}
