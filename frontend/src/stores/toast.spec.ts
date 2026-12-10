import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useToastStore } from './toast'

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.useRealTimers()
})

describe('toast store', () => {
  it('adds a toast with the given kind', () => {
    const toast = useToastStore()
    toast.push('Saved', 'success')
    expect(toast.toasts).toHaveLength(1)
    expect(toast.toasts[0]).toMatchObject({ message: 'Saved', kind: 'success' })
  })

  it('defaults to a success toast', () => {
    const toast = useToastStore()
    toast.push('Done')
    expect(toast.toasts[0].kind).toBe('success')
  })

  it('removes a toast after its duration', () => {
    const toast = useToastStore()
    toast.push('Temporary', 'error', 1000)
    vi.advanceTimersByTime(999)
    expect(toast.toasts).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(toast.toasts).toHaveLength(0)
  })

  it('keeps a toast with zero duration until dismissed', () => {
    const toast = useToastStore()
    const id = toast.push('Sticky', 'error', 0)
    vi.advanceTimersByTime(60_000)
    expect(toast.toasts).toHaveLength(1)
    toast.dismiss(id)
    expect(toast.toasts).toHaveLength(0)
  })

  it('dismisses only the chosen toast', () => {
    const toast = useToastStore()
    const first = toast.push('First', 'success', 0)
    toast.push('Second', 'success', 0)
    toast.dismiss(first)
    expect(toast.toasts.map((item) => item.message)).toEqual(['Second'])
  })
})
