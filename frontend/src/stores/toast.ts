import { defineStore } from 'pinia'
import ToastEventBus from 'primevue/toasteventbus'

export type ToastKind = 'success' | 'error'

const DEFAULT_DURATION_MS = 5000

export const useToastStore = defineStore('toast', () => {
  function push(message: string, kind: ToastKind = 'success', duration = DEFAULT_DURATION_MS) {
    ToastEventBus.emit('add', {
      severity: kind === 'error' ? 'error' : 'success',
      detail: message,
      life: duration > 0 ? duration : undefined,
    })
  }

  return { push }
})
