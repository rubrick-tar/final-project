import { describe, expect, it, vi } from 'vitest'
import { parseEvents } from './agentStream'

vi.mock('./api', () => ({ api: { defaults: { baseURL: '/api' } }, refreshSession: vi.fn(), handleAuthFailure: vi.fn() }))

describe('parseEvents', () => {
  it('parses complete events and keeps the unfinished rest', () => {
    const { events, rest } = parseEvents('event: text\ndata: {"delta":"Hi"}\n\nevent: done\ndata: {"rep')
    expect(events).toEqual([['text', { delta: 'Hi' }]])
    expect(rest).toBe('event: done\ndata: {"rep')
  })

  it('parses several events in one chunk', () => {
    const { events, rest } = parseEvents('event: a\ndata: {"x":1}\n\nevent: b\ndata: {"y":2}\n\n')
    expect(events).toEqual([
      ['a', { x: 1 }],
      ['b', { y: 2 }],
    ])
    expect(rest).toBe('')
  })
})
