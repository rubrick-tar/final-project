import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { StreamError, streamChat } from '../services/agentStream'
import { toChatItems, useAssistantStore } from './assistant'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

vi.mock('../services/agentStream', async (original) => ({
  ...(await original<typeof import('../services/agentStream')>()),
  streamChat: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const del = vi.mocked(api.delete)
const stream = vi.mocked(streamChat)

const approval = {
  id: 'a1',
  conversation_id: 'c1',
  tool_name: 'update_case_status',
  arguments: { case_id: 'k1', number: 7, status: 'Approved' },
  status: 'pending',
  created_at: '',
  resolved_at: null,
}

function row(role: string, content: string, tool_call_id: string | null = null) {
  return { id: content, role, content, tool_name: tool_call_id ? 'search_emails' : null, tool_call_id, created_at: '' }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  get.mockResolvedValue({ data: [] })
})

describe('assistant store', () => {
  it('maps stored messages and joins tool results to their calls', () => {
    const items = toChatItems([
      row('user', 'Hi'),
      row('tool_call', '{"query":""}', 't1') as never,
      row('tool', '[]', 't1') as never,
      row('assistant', 'Nothing found'),
    ] as never)
    expect(items).toEqual([
      { kind: 'user', text: 'Hi' },
      { kind: 'tool', id: 't1', name: 'search_emails', args: '{"query":""}', result: '[]' },
      { kind: 'assistant', text: 'Nothing found' },
    ])
  })

  it('streams tool calls, text and the final reply', async () => {
    stream.mockImplementation(async (_body, onEvent) => {
      onEvent('tool_call', { id: 't1', name: 'search_cases', args: '{}' })
      onEvent('tool_result', { id: 't1', name: 'search_cases', content: '[]' })
      onEvent('text', { delta: 'No ' })
      onEvent('text', { delta: 'cases' })
      onEvent('done', { conversation_id: 'c1', reply: 'No cases.', approvals: [approval] })
    })
    const store = useAssistantStore()

    expect(await store.send('  Any cases?  ')).toBe(true)
    expect(stream).toHaveBeenCalledWith({ message: 'Any cases?' }, expect.any(Function))
    expect(store.items).toEqual([
      { kind: 'user', text: 'Any cases?' },
      { kind: 'tool', id: 't1', name: 'search_cases', args: '{}', result: '[]' },
      { kind: 'assistant', text: 'No cases.' },
    ])
    expect(store.activeId).toBe('c1')
    expect(store.approvals).toEqual([approval])
    expect(get).toHaveBeenCalledWith('/agent/conversations')

    stream.mockResolvedValue(undefined)
    await store.send('Next')
    expect(stream).toHaveBeenLastCalledWith({ message: 'Next', conversation_id: 'c1' }, expect.any(Function))
  })

  it('removes the unanswered turn and shows the error', async () => {
    stream.mockImplementation(async (_body, onEvent) => {
      onEvent('text', { delta: 'Partial' })
      onEvent('error', { status: 429, detail: 'LLM rate limit reached, try again later' })
    })
    const store = useAssistantStore()

    expect(await store.send('Hi')).toBe(false)
    expect(store.items).toEqual([])
    expect(store.sendError).toBe('LLM rate limit reached, try again later')
    expect(store.sending).toBe(false)
  })

  it('treats a stream that ends without a reply as an error', async () => {
    stream.mockImplementation(async (_body, onEvent) => {
      onEvent('tool_call', { id: 'c1', name: 'update_case_status', args: '{}' })
    })
    const store = useAssistantStore()

    expect(await store.send('Hi')).toBe(false)
    expect(store.items).toEqual([])
    expect(store.sendError).toBe('The assistant stopped unexpectedly. Try again.')
  })

  it('shows a connection error when the stream cannot start', async () => {
    stream.mockRejectedValue(new TypeError('Failed to fetch'))
    const store = useAssistantStore()
    await store.send('Hi')
    expect(store.sendError).toBe('Cannot reach the assistant. Check your connection.')
    stream.mockRejectedValue(new StreamError('Conversation not found', 404))
    await store.send('Hi')
    expect(store.sendError).toBe('Conversation not found')
  })

  it('opens a conversation with its pending approvals', async () => {
    get.mockImplementation(async (url: string) =>
      url === '/agent/approvals' ? { data: [approval, { ...approval, id: 'a2', conversation_id: 'c2' }] } : { data: [row('user', 'Hi')] },
    )
    const store = useAssistantStore()
    await store.open('c1')
    expect(store.items).toEqual([{ kind: 'user', text: 'Hi' }])
    expect(store.approvals.map((item) => item.id)).toEqual(['a1'])
  })

  it('removes an approval after it is resolved', async () => {
    post.mockResolvedValue({ data: { approval: { ...approval, status: 'approved' }, result: { status: 'Approved' } } })
    const store = useAssistantStore()
    store.approvals = [approval as never]
    await store.resolve('a1', 'approve')
    expect(post).toHaveBeenCalledWith('/agent/approvals/a1/approve')
    expect(store.approvals).toEqual([])
  })

  it('deletes a conversation and clears it when it is open', async () => {
    del.mockResolvedValue({ data: null })
    const store = useAssistantStore()
    store.conversations = [{ id: 'c1' }, { id: 'c2' }] as never
    store.activeId = 'c1'
    store.items = [{ kind: 'user', text: 'Hi' }]
    store.approvals = [approval as never]

    await store.remove('c1')
    expect(del).toHaveBeenCalledWith('/agent/conversations/c1')
    expect(store.conversations).toEqual([{ id: 'c2' }])
    expect(store.activeId).toBeNull()
    expect(store.items).toEqual([])
    expect(store.approvals).toEqual([])
  })
})
