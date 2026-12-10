import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import type { TokenPair } from '../types/auth'
import { tokenStorage } from './tokenStorage'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api',
})

let onAuthFailure: () => void = () => {}

export function handleAuthFailure() {
  tokenStorage.clear()
  onAuthFailure()
}
let refreshing: Promise<string> | null = null

export function setAuthFailureHandler(handler: () => void) {
  onAuthFailure = handler
}

async function refreshAccessToken(): Promise<string> {
  const refreshToken = tokenStorage.getRefresh()
  if (!refreshToken) throw new Error('No refresh token')
  const { data } = await axios.post<TokenPair>(
    `${api.defaults.baseURL}/auth/refresh`,
    { refresh_token: refreshToken },
  )
  tokenStorage.set(data)
  return data.access_token
}

export function refreshSession(): Promise<string> {
  refreshing ??= refreshAccessToken().finally(() => {
    refreshing = null
  })
  return refreshing
}

api.interceptors.request.use((config) => {
  const token = tokenStorage.getAccess()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    const isAuthRoute = config?.url?.startsWith('/auth/')
    if (error.response?.status !== 401 || !config || config._retried || isAuthRoute) {
      throw error
    }
    config._retried = true
    let token: string
    try {
      token = await refreshSession()
    } catch {
      tokenStorage.clear()
      onAuthFailure()
      throw error
    }
    config.headers.Authorization = `Bearer ${token}`
    return api(config)
  },
)
