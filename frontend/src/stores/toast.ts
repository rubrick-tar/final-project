import { ref } from 'vue'
import { defineStore } from 'pinia'

export type ToastKind = 'success' | 'error'

export interface Toast {
  id: number
  message: string
  kind: ToastKind
}

const DEFAULT_DURATION_MS = 5000

export const useToastStore = defineStore('toast', () => {
  const toasts = ref<Toast[]>([])
  let nextId = 1

  function dismiss(id: number) {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }

  function push(message: string, kind: ToastKind = 'success', duration = DEFAULT_DURATION_MS) {
    const id = nextId++
    toasts.value.push({ id, message, kind })
    if (duration > 0) setTimeout(() => dismiss(id), duration)
    return id
  }

  return { toasts, push, dismiss }
})
