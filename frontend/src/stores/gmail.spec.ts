import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useGmailStore } from './gmail'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const del = vi.mocked(api.delete)

const account = (id: string) => ({ id, email_address: `${id}@gmail.com`, created_at: '2026-01-01T00:00:00Z' })

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('gmail store', () => {
  it('loads connected accounts', async () => {
    get.mockResolvedValue({ data: [account('a'), account('b')] })
    const store = useGmailStore()
    await store.load()
    expect(store.accounts).toHaveLength(2)
    expect(get).toHaveBeenCalledWith('/gmail/accounts')
  })

  it('returns the authorize url', async () => {
    get.mockResolvedValue({ data: { authorize_url: 'https://accounts.google.com/x' } })
    expect(await useGmailStore().authorizeUrl()).toBe('https://accounts.google.com/x')
  })

  it('removes an account after disconnecting', async () => {
    get.mockResolvedValue({ data: [account('a'), account('b')] })
    del.mockResolvedValue({})
    const store = useGmailStore()
    await store.load()
    await store.disconnect('a')
    expect(del).toHaveBeenCalledWith('/gmail/accounts/a')
    expect(store.accounts.map((a) => a.id)).toEqual(['b'])
  })

  it('keeps the account when disconnecting fails', async () => {
    get.mockResolvedValue({ data: [account('a')] })
    del.mockRejectedValue(new Error('boom'))
    const store = useGmailStore()
    await store.load()
    await expect(store.disconnect('a')).rejects.toThrow()
    expect(store.accounts).toHaveLength(1)
  })
})
