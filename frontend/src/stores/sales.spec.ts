import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { PAGE_SIZE, useSalesStore } from './sales'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const del = vi.mocked(api.delete)

function record(id: string, serial = 'SN-1') {
  return {
    id,
    serial_number: serial,
    product: 'Printer',
    model: null,
    sold_on: '2026-03-15',
    channel: null,
    order_number: null,
    customer_email: null,
    created_at: '2026-03-16T10:00:00Z',
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('sales store', () => {
  it('loads a page of records', async () => {
    get.mockResolvedValue({ data: { items: [record('1')], total: 1 } })
    const store = useSalesStore()
    await store.load()
    expect(get).toHaveBeenCalledWith('/sales-records', { params: { q: undefined, limit: PAGE_SIZE, offset: 0 } })
    expect(store.records).toHaveLength(1)
    expect(store.total).toBe(1)
  })

  it('keeps an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('offline'))
    const store = useSalesStore()
    await store.load()
    expect(store.error).not.toBe('')
    expect(store.loading).toBe(false)
  })

  it('searches from the first page and pages by offset', async () => {
    get.mockResolvedValue({ data: { items: [], total: 120 } })
    const store = useSalesStore()
    await store.goTo(50)
    await store.search('  sn-1 ')
    expect(get).toHaveBeenLastCalledWith('/sales-records', { params: { q: 'sn-1', limit: PAGE_SIZE, offset: 0 } })
    await store.goTo(-10)
    expect(store.offset).toBe(0)
  })

  it('checks a file without reloading and reloads after a real import', async () => {
    post.mockResolvedValue({ data: { created: 2, updated: 0, errors: [], dry_run: true } })
    get.mockResolvedValue({ data: { items: [record('1')], total: 1 } })
    const store = useSalesStore()

    const checked = await store.importCsv('csv', true)
    expect(post).toHaveBeenCalledWith('/sales-records/import', { content: 'csv', dry_run: true })
    expect(checked.created).toBe(2)
    expect(get).not.toHaveBeenCalled()

    await store.importCsv('csv', false)
    expect(post).toHaveBeenLastCalledWith('/sales-records/import', { content: 'csv', dry_run: false })
    expect(get).toHaveBeenCalledTimes(1)
  })

  it('removes a record and lowers the total', async () => {
    get.mockResolvedValue({ data: { items: [record('1'), record('2', 'SN-2')], total: 2 } })
    del.mockResolvedValue({})
    const store = useSalesStore()
    await store.load()
    await store.remove('1')
    expect(del).toHaveBeenCalledWith('/sales-records/1')
    expect(store.records.map((item) => item.id)).toEqual(['2'])
    expect(store.total).toBe(1)
  })
})
