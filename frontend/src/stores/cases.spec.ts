import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useCasesStore } from './cases'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const patch = vi.mocked(api.patch)

function item(id: string, number: number, status = 'New') {
  return {
    id,
    number,
    case_type: 'Warranty Claim',
    status,
    customer_name: 'Anna',
    customer_email: null,
    product_name: 'Printer',
    product_model: null,
    serial_number: null,
    purchase_date: null,
    proof_of_purchase: false,
    issue_description: null,
    desired_resolution: null,
    warranty_status: null,
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-01T10:00:00Z',
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('cases store', () => {
  it('loads a page and sends only the filters that are set', async () => {
    get.mockResolvedValue({ data: { items: [item('1', 1)], total: 41 } })
    const store = useCasesStore()
    store.filters = { q: '  anna ', caseType: '', status: 'New' }
    await store.load(2)
    expect(get).toHaveBeenCalledWith('/cases', { params: { limit: 20, offset: 20, q: 'anna', status: 'New' } })
    expect(store.total).toBe(41)
    expect(store.page).toBe(2)
  })

  it('keeps an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('offline'))
    const store = useCasesStore()
    await store.load()
    expect(store.error).not.toBe('')
    expect(store.loading).toBe(false)
  })

  it('ignores a stale response', async () => {
    let resolveFirst: (value: unknown) => void = () => {}
    get.mockReturnValueOnce(new Promise((resolve) => (resolveFirst = resolve)))
    get.mockResolvedValueOnce({ data: { items: [item('2', 2)], total: 1 } })
    const store = useCasesStore()
    const first = store.load()
    await store.load()
    resolveFirst({ data: { items: [item('1', 1)], total: 1 } })
    await first
    expect(store.items.map((c) => c.id)).toEqual(['2'])
  })

  it('tracks whether filters are active and resets them', () => {
    const store = useCasesStore()
    expect(store.hasFilters).toBe(false)
    store.filters.status = 'Closed'
    expect(store.hasFilters).toBe(true)
    store.resetFilters()
    expect(store.hasFilters).toBe(false)
  })

  it('loads stats and details with separate errors', async () => {
    get.mockRejectedValueOnce(new Error('x'))
    const store = useCasesStore()
    await store.loadStats()
    expect(store.statsError).not.toBe('')
    get.mockResolvedValueOnce({ data: { ...item('1', 1), warranty_reasons: [], missing_info: [], emails: [] } })
    await store.loadDetail('1')
    expect(get).toHaveBeenLastCalledWith('/cases/1')
    expect(store.detail?.id).toBe('1')
    expect(store.detailError).toBe('')
  })

  it('updates the status in the list and in the open details', async () => {
    get.mockResolvedValueOnce({ data: { items: [item('1', 1)], total: 1 } })
    get.mockResolvedValueOnce({ data: { ...item('1', 1), warranty_reasons: [], missing_info: [], emails: [] } })
    patch.mockResolvedValue({ data: item('1', 1, 'Approved') })
    const store = useCasesStore()
    await store.load()
    await store.loadDetail('1')
    await store.setStatus('1', 'Approved')
    expect(patch).toHaveBeenCalledWith('/cases/1/status', { status: 'Approved' })
    expect(store.items[0].status).toBe('Approved')
    expect(store.detail?.status).toBe('Approved')
  })

  it('scans and reloads the first page', async () => {
    post.mockResolvedValue({ data: { scanned: 3, cases_created: 2, failed: 0, remaining: 0, stopped_by_limit: false } })
    get.mockResolvedValue({ data: { items: [], total: 0 } })
    const store = useCasesStore()
    const result = await store.scan()
    expect(post).toHaveBeenCalledWith('/cases/scan')
    expect(result.cases_created).toBe(2)
    expect(store.scanning).toBe(false)
    expect(get).toHaveBeenCalled()
  })

  it('saves the edited fields and refreshes the case with the new warranty notes', async () => {
    const changes = {
      customer_name: 'Anna',
      customer_email: '',
      product_name: 'laser printer',
      product_model: 'HL-1110',
      serial_number: 'E73512K4N901',
      purchase_date: '2026-03-15',
      proof_of_purchase: true,
      issue_description: 'Red light',
      desired_resolution: '',
    }
    get.mockResolvedValueOnce({ data: { ...item('1', 1), warranty_reasons: [], missing_info: [], emails: [] } })
    patch.mockResolvedValue({ data: { ...item('1', 1), serial_number: 'E73512K4N901' } })
    get.mockResolvedValueOnce({
      data: { ...item('1', 1), serial_number: 'E73512K4N901', warranty_reasons: ['ok'], missing_info: [], emails: [] },
    })
    const store = useCasesStore()
    await store.loadDetail('1')
    await store.updateCase('1', changes)
    expect(patch).toHaveBeenCalledWith('/cases/1', changes)
    expect(store.detail?.serial_number).toBe('E73512K4N901')
    expect(store.detail?.warranty_reasons).toEqual(['ok'])
    expect(store.detailLoading).toBe(false)
  })

  it('keeps the case unchanged when saving fails', async () => {
    get.mockResolvedValueOnce({ data: { ...item('1', 1), warranty_reasons: [], missing_info: [], emails: [] } })
    patch.mockRejectedValue(new Error('invalid'))
    const store = useCasesStore()
    await store.loadDetail('1')
    await expect(store.updateCase('1', {} as never)).rejects.toThrow()
    expect(store.detail?.serial_number).toBeNull()
  })
})
