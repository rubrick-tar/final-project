import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import ToastEventBus from 'primevue/toasteventbus'
import { useToastStore } from './toast'

const emit = vi.spyOn(ToastEventBus, 'emit')

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  emit.mockClear()
})

describe('toast store', () => {
  it('sends a success toast by default', () => {
    useToastStore().push('Done')
    expect(emit).toHaveBeenCalledWith('add', { severity: 'success', detail: 'Done', life: 5000 })
  })

  it('maps the error kind and custom duration', () => {
    useToastStore().push('Failed', 'error', 1000)
    expect(emit).toHaveBeenCalledWith('add', { severity: 'error', detail: 'Failed', life: 1000 })
  })

  it('keeps a toast with zero duration until dismissed', () => {
    useToastStore().push('Sticky', 'error', 0)
    expect(emit).toHaveBeenCalledWith('add', { severity: 'error', detail: 'Sticky', life: undefined })
  })
})
