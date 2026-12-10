import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api, setAuthFailureHandler } from '../services/api'
import { tokenStorage } from '../services/tokenStorage'
import type { TokenPair, User } from '../types/auth'
import { useToastStore } from './toast'

export interface RegisterPayload {
  email: string
  password: string
  full_name?: string | null
}

export const useAuthStore = defineStore('auth', () => {
  const toast = useToastStore()
  const user = ref<User | null>(null)
  const hasSession = ref(tokenStorage.getRefresh() !== null)
  const isAuthenticated = computed(() => hasSession.value)

  function resetSession() {
    tokenStorage.clear()
    user.value = null
    hasSession.value = false
  }

  setAuthFailureHandler(() => {
    resetSession()
    toast.push('Your session has expired. Sign in again.', 'error')
  })

  async function fetchUser() {
    const { data } = await api.get<User>('/users/me')
    user.value = data
  }

  async function updateProfile(fullName: string | null) {
    const { data } = await api.patch<User>('/users/me', { full_name: fullName })
    user.value = data
  }

  async function changePassword(currentPassword: string, newPassword: string) {
    await api.post('/users/me/password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
    resetSession()
  }

  async function login(email: string, password: string) {
    const { data } = await api.post<TokenPair>('/auth/login', { email, password })
    tokenStorage.set(data)
    hasSession.value = true
    await fetchUser()
  }

  async function register(payload: RegisterPayload) {
    await api.post<User>('/auth/register', payload)
    await login(payload.email, payload.password)
  }

  async function logout() {
    const refreshToken = tokenStorage.getRefresh()
    try {
      if (refreshToken) await api.post('/auth/logout', { refresh_token: refreshToken })
    } finally {
      resetSession()
    }
  }

  async function init() {
    if (!hasSession.value || user.value) return
    try {
      await fetchUser()
    } catch {
      resetSession()
    }
  }

  return { user, isAuthenticated, login, register, logout, fetchUser, updateProfile, changePassword, init }
})
