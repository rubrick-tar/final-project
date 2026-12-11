import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useWarrantyStore } from './warranty'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const del = vi.mocked(api.delete)

function rule(id: string, product: string, months = 12) {
  return { id, product, months, created_at: '2026-01-01T10:00:00Z' }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('warranty store', () => {
  it('loads rules', async () => {
    get.mockResolvedValue({ data: [rule('1', 'Printers')] })
    const store = useWarrantyStore()
    await store.load()
    expect(get).toHaveBeenCalledWith('/warranty-rules')
    expect(store.rules).toHaveLength(1)
    expect(store.error).toBe('')
  })

  it('keeps an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('offline'))
    const store = useWarrantyStore()
    await store.load()
    expect(store.error).not.toBe('')
    expect(store.loading).toBe(false)
  })

  it('adds a rule and keeps the list sorted', async () => {
    get.mockResolvedValue({ data: [rule('1', 'Printers')] })
    post.mockResolvedValue({ data: rule('2', 'Laptops', 24) })
    const store = useWarrantyStore()
    await store.load()
    await store.add('Laptops', 24)
    expect(post).toHaveBeenCalledWith('/warranty-rules', { product: 'Laptops', months: 24 })
    expect(store.rules.map((item) => item.product)).toEqual(['Laptops', 'Printers'])
  })

  it('removes a rule', async () => {
    get.mockResolvedValue({ data: [rule('1', 'Printers'), rule('2', 'Laptops')] })
    del.mockResolvedValue({})
    const store = useWarrantyStore()
    await store.load()
    await store.remove('1')
    expect(del).toHaveBeenCalledWith('/warranty-rules/1')
    expect(store.rules.map((item) => item.id)).toEqual(['2'])
  })
})
