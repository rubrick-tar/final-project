import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { filterRules, useWarrantyStore } from './warranty'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const put = vi.mocked(api.put)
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

  it('updates a rule and keeps the list sorted', async () => {
    get.mockResolvedValue({ data: [rule('1', 'Laptops'), rule('2', 'Printers')] })
    put.mockResolvedValue({ data: rule('1', 'Zebra printers', 36) })
    const store = useWarrantyStore()
    await store.load()
    await store.update('1', 'Zebra printers', 36)
    expect(put).toHaveBeenCalledWith('/warranty-rules/1', { product: 'Zebra printers', months: 36 })
    expect(store.rules.map((item) => [item.id, item.months])).toEqual([['2', 12], ['1', 36]])
  })

  it('keeps the rule unchanged when the update fails', async () => {
    get.mockResolvedValue({ data: [rule('1', 'Printers')] })
    put.mockRejectedValue(new Error('conflict'))
    const store = useWarrantyStore()
    await store.load()
    await expect(store.update('1', 'Laptops', 6)).rejects.toThrow()
    expect(store.rules[0].product).toBe('Printers')
  })

  it('checks a rules file without reloading and reloads after a real import', async () => {
    post.mockResolvedValue({ data: { created: 1, updated: 1, errors: [], dry_run: true } })
    get.mockResolvedValue({ data: [rule('1', 'Printers')] })
    const store = useWarrantyStore()

    const checked = await store.importCsv('csv', true)
    expect(post).toHaveBeenCalledWith('/warranty-rules/import', { content: 'csv', dry_run: true })
    expect(checked.updated).toBe(1)
    expect(get).not.toHaveBeenCalled()

    await store.importCsv('csv', false)
    expect(get).toHaveBeenCalledTimes(1)
    expect(store.rules).toHaveLength(1)
  })
})

describe('filterRules', () => {
  const rules = [rule('1', 'Laser printer', 24), rule('2', 'Laptop', 12), rule('3', 'Headphones', 6)]

  it('returns everything without filters', () => {
    expect(filterRules(rules, '', null, null)).toHaveLength(3)
    expect(filterRules(rules, '   ', null, null)).toHaveLength(3)
  })

  it('searches the product name ignoring case', () => {
    expect(filterRules(rules, 'LAP', null, null).map((item) => item.id)).toEqual(['2'])
    expect(filterRules(rules, 'pr', null, null).map((item) => item.id)).toEqual(['1'])
  })

  it('filters by a month range, both ends included', () => {
    expect(filterRules(rules, '', 12, null).map((item) => item.id)).toEqual(['1', '2'])
    expect(filterRules(rules, '', null, 12).map((item) => item.id)).toEqual(['2', '3'])
    expect(filterRules(rules, '', 7, 23)).toEqual([rules[1]])
  })

  it('combines the filters and can match nothing', () => {
    expect(filterRules(rules, 'la', 20, null).map((item) => item.id)).toEqual(['1'])
    expect(filterRules(rules, 'la', 30, null)).toEqual([])
  })
})
