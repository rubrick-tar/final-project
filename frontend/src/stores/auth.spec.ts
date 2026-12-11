import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api, setAuthFailureHandler } from '../services/api'
import { tokenStorage } from '../services/tokenStorage'
import { useAuthStore } from './auth'
import ToastEventBus from 'primevue/toasteventbus'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)

const tokens = { access_token: 'access', refresh_token: 'refresh', token_type: 'bearer' }
const user = {
  id: '1',
  email: 'a@example.com',
  full_name: null,
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
}

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('auth store', () => {
  it('starts unauthenticated without stored tokens', () => {
    const auth = useAuthStore()
    expect(auth.isAuthenticated).toBe(false)
    expect(auth.user).toBeNull()
  })

  it('starts authenticated when a refresh token is stored', () => {
    tokenStorage.set(tokens)
    expect(useAuthStore().isAuthenticated).toBe(true)
  })

  it('login stores tokens and loads the user', async () => {
    post.mockResolvedValueOnce({ data: tokens })
    get.mockResolvedValueOnce({ data: user })
    const auth = useAuthStore()

    await auth.login('a@example.com', 'Secret-password-1')

    expect(post).toHaveBeenCalledWith('/auth/login', {
      email: 'a@example.com',
      password: 'Secret-password-1',
    })
    expect(tokenStorage.getAccess()).toBe('access')
    expect(tokenStorage.getRefresh()).toBe('refresh')
    expect(auth.isAuthenticated).toBe(true)
    expect(auth.user).toEqual(user)
  })

  it('login failure leaves the store unauthenticated', async () => {
    post.mockRejectedValueOnce(new Error('401'))
    const auth = useAuthStore()

    await expect(auth.login('a@example.com', 'wrong')).rejects.toThrow()

    expect(auth.isAuthenticated).toBe(false)
    expect(tokenStorage.getRefresh()).toBeNull()
  })

  it('register creates the account and then logs in', async () => {
    post.mockResolvedValueOnce({ data: user }).mockResolvedValueOnce({ data: tokens })
    get.mockResolvedValueOnce({ data: user })
    const auth = useAuthStore()

    await auth.register({ email: 'a@example.com', password: 'Secret-password-1', full_name: 'Ann' })

    expect(post).toHaveBeenNthCalledWith(1, '/auth/register', {
      email: 'a@example.com',
      password: 'Secret-password-1',
      full_name: 'Ann',
    })
    expect(post).toHaveBeenNthCalledWith(2, '/auth/login', {
      email: 'a@example.com',
      password: 'Secret-password-1',
    })
    expect(auth.isAuthenticated).toBe(true)
  })

  it('register failure does not log in', async () => {
    post.mockRejectedValueOnce(new Error('409'))
    const auth = useAuthStore()

    await expect(
      auth.register({ email: 'a@example.com', password: 'Secret-password-1' }),
    ).rejects.toThrow()

    expect(post).toHaveBeenCalledTimes(1)
    expect(auth.isAuthenticated).toBe(false)
  })

  it('logout revokes the refresh token and clears the session', async () => {
    tokenStorage.set(tokens)
    post.mockResolvedValueOnce({ data: null })
    const auth = useAuthStore()
    auth.user = user

    await auth.logout()

    expect(post).toHaveBeenCalledWith('/auth/logout', { refresh_token: 'refresh' })
    expect(auth.isAuthenticated).toBe(false)
    expect(auth.user).toBeNull()
    expect(tokenStorage.getAccess()).toBeNull()
  })

  it('logout clears the session even if the request fails', async () => {
    tokenStorage.set(tokens)
    post.mockRejectedValueOnce(new Error('network'))
    const auth = useAuthStore()

    await expect(auth.logout()).rejects.toThrow()

    expect(auth.isAuthenticated).toBe(false)
    expect(tokenStorage.getRefresh()).toBeNull()
  })

  it('init loads the user when a session exists', async () => {
    tokenStorage.set(tokens)
    get.mockResolvedValueOnce({ data: user })
    const auth = useAuthStore()

    await auth.init()

    expect(auth.user).toEqual(user)
  })

  it('updateProfile sends the new name and stores the updated user', async () => {
    const updated = { ...user, full_name: 'Ann' }
    const patch = vi.mocked(api.patch).mockResolvedValueOnce({ data: updated })
    const auth = useAuthStore()

    await auth.updateProfile('Ann')

    expect(patch).toHaveBeenCalledWith('/users/me', { full_name: 'Ann' })
    expect(auth.user).toEqual(updated)
  })

  it('changePassword sends both passwords and clears the session', async () => {
    tokenStorage.set(tokens)
    post.mockResolvedValueOnce({ data: null })
    const auth = useAuthStore()
    auth.user = user

    await auth.changePassword('Secret-password-1', 'Other-password-2')

    expect(post).toHaveBeenCalledWith('/users/me/password', {
      current_password: 'Secret-password-1',
      new_password: 'Other-password-2',
    })
    expect(auth.isAuthenticated).toBe(false)
    expect(auth.user).toBeNull()
    expect(tokenStorage.getRefresh()).toBeNull()
  })

  it('changePassword failure keeps the session', async () => {
    tokenStorage.set(tokens)
    post.mockRejectedValueOnce(new Error('400'))
    const auth = useAuthStore()

    await expect(auth.changePassword('wrong', 'Other-password-2')).rejects.toThrow()

    expect(auth.isAuthenticated).toBe(true)
    expect(tokenStorage.getRefresh()).toBe('refresh')
  })

  it('init does nothing without a session', async () => {
    const auth = useAuthStore()

    await auth.init()

    expect(get).not.toHaveBeenCalled()
  })

  it('init resets the session when the user cannot be loaded', async () => {
    tokenStorage.set(tokens)
    get.mockRejectedValueOnce(new Error('401'))
    const auth = useAuthStore()

    await auth.init()

    expect(auth.isAuthenticated).toBe(false)
    expect(tokenStorage.getRefresh()).toBeNull()
  })

  it('resets the session when the api reports an auth failure', () => {
    tokenStorage.set(tokens)
    const auth = useAuthStore()
    auth.user = user

    const emit = vi.spyOn(ToastEventBus, 'emit')
    const handler = vi.mocked(setAuthFailureHandler).mock.calls[0][0]
    handler()

    expect(auth.isAuthenticated).toBe(false)
    expect(auth.user).toBeNull()
    expect(emit).toHaveBeenCalledWith('add', expect.objectContaining({ severity: 'error' }))
  })
})
