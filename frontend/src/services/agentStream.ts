import { api, handleAuthFailure, refreshSession } from './api'
import { tokenStorage } from './tokenStorage'

export class StreamError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

export type StreamHandler = (event: string, data: Record<string, unknown>) => void

function post(body: object, token: string | null) {
  return fetch(`${api.defaults.baseURL}/agent/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(body),
  })
}

async function open(body: object) {
  let response = await post(body, tokenStorage.getAccess())
  if (response.status === 401) {
    try {
      response = await post(body, await refreshSession())
    } catch {
      handleAuthFailure()
      throw new StreamError('Your session has expired. Sign in again.', 401)
    }
  }
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => ({}))
    const detail = typeof data?.detail === 'string' ? data.detail : 'The assistant request failed.'
    throw new StreamError(detail, response.status)
  }
  return response.body
}

export function parseEvents(buffer: string): { events: [string, Record<string, unknown>][]; rest: string } {
  const blocks = buffer.split('\n\n')
  const rest = blocks.pop() ?? ''
  const events: [string, Record<string, unknown>][] = []
  for (const block of blocks) {
    let name = 'message'
    let data = ''
    for (const line of block.split('\n')) {
      if (line.startsWith('event: ')) name = line.slice(7)
      else if (line.startsWith('data: ')) data += line.slice(6)
    }
    if (data) events.push([name, JSON.parse(data)])
  }
  return { events, rest }
}

export async function streamChat(body: { message: string; conversation_id?: string }, onEvent: StreamHandler) {
  const reader = (await open(body)).pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    const parsed = parseEvents(buffer + value)
    buffer = parsed.rest
    for (const [name, data] of parsed.events) onEvent(name, data)
  }
}
