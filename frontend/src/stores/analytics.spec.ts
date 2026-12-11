import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useAnalyticsStore } from './analytics'

vi.mock('../services/api', () => ({
  api: { get: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)

const tasks = { total: 3, overdue: 1, by_status: { todo: 2, in_progress: 1, done: 0 }, by_priority: { low: 0, medium: 3, high: 0 } }
const agent = { runs: 2, errors: 0, error_rate: 0, avg_duration_ms: 1500 }

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('analytics store', () => {
  it('loads the three reports in parallel', async () => {
    get.mockImplementation(async (url: string) => ({
      data: url.endsWith('tasks') ? tasks : url.endsWith('agent') ? agent : { total: 5 },
    }))
    const store = useAnalyticsStore()

    await store.load()

    expect(get).toHaveBeenCalledWith('/analytics/tasks')
    expect(get).toHaveBeenCalledWith('/analytics/emails')
    expect(get).toHaveBeenCalledWith('/analytics/agent')
    expect(store.tasks).toEqual(tasks)
    expect(store.agent).toEqual(agent)
    expect(store.loading).toBe(false)
  })

  it('keeps the other reports when one fails and reports its error', async () => {
    get.mockImplementation(async (url: string) => {
      if (url.endsWith('emails')) throw new Error('boom')
      return { data: url.endsWith('tasks') ? tasks : agent }
    })
    const store = useAnalyticsStore()

    await store.load()

    expect(store.tasks).toEqual(tasks)
    expect(store.emails).toBeNull()
    expect(store.errors.emails).not.toBe('')
    expect(store.errors.tasks).toBe('')
  })
})
