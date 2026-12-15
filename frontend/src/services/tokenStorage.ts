import type { TokenPair } from '../types/auth'

const ACCESS_KEY = 'warrantydesk.access_token'
const REFRESH_KEY = 'warrantydesk.refresh_token'

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  set(tokens: Pick<TokenPair, 'access_token' | 'refresh_token'>) {
    localStorage.setItem(ACCESS_KEY, tokens.access_token)
    localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}
