import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useFollowUpsStore } from './followups'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)

function item(id: string) {
  return {
    id,
    reason: 'Asks for a reply',
    created_at: '2026-01-01T10:00:00Z',
    email_id: `e${id}`,
    sender: 'Olena <o@example.com>',
    subject: 'Report',
    snippet: 'Could you send it?',
    received_at: '2026-01-01T09:00:00Z',
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('follow-ups store', () => {
  it('loads follow-ups', async () => {
    get.mockResolvedValue({ data: [item('1'), item('2')] })
    const store = useFollowUpsStore()
    await store.load()
    expect(get).toHaveBeenCalledWith('/follow-ups')
    expect(store.items).toHaveLength(2)
    expect(store.error).toBe('')
    expect(store.loading).toBe(false)
  })

  it('keeps an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('boom'))
    const store = useFollowUpsStore()
    await store.load()
    expect(store.error).toBe('Could not load follow-ups.')
    expect(store.loading).toBe(false)
  })

  it('removes an item after resolving it', async () => {
    get.mockResolvedValue({ data: [item('1'), item('2')] })
    post.mockResolvedValue({ data: undefined })
    const store = useFollowUpsStore()
    await store.load()
    await store.resolve('1')
    expect(post).toHaveBeenCalledWith('/follow-ups/1/resolve')
    expect(store.items.map((i) => i.id)).toEqual(['2'])
  })
})
