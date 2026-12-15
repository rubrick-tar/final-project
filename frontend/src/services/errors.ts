import { isAxiosError } from 'axios'

export function getErrorMessage(error: unknown, fallback = 'Something went wrong. Try again.') {
  if (!isAxiosError(error)) return fallback
  if (!error.response) return 'Cannot reach the server. Check your connection.'
  const { status, data } = error.response
  if (status === 429) return 'Too many attempts. Try again in a minute.'
  if (status === 401) return 'Incorrect email or password.'
  if (status === 409) return typeof data?.detail === 'string' ? data.detail : 'An account with this email already exists.'
  if (status === 422 && Array.isArray(data?.detail) && data.detail[0]?.msg) {
    return String(data.detail[0].msg).replace(/^Value error, /, '')
  }
  if (typeof data?.detail === 'string') return data.detail
  return fallback
}
