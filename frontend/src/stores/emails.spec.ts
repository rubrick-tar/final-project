import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useEmailsStore } from './emails'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)

function email(id: string) {
  return {
    id,
    connected_account_id: 'a',
    thread_id: null,
    sender: 'Olena <o@example.com>',
    subject: `Subject ${id}`,
    snippet: 'text',
    received_at: '2026-01-01T10:00:00Z',
    has_attachments: false,
    is_read: false,
    is_spam: false,
    summary: null,
    category: null,
    priority: null,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('emails store', () => {
  it('loads the first page', async () => {
    get.mockResolvedValue({ data: { items: [email('1'), email('2')], total: 2, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    await store.load()
    expect(store.items).toHaveLength(2)
    expect(store.pages).toBe(1)
    expect(get).toHaveBeenCalledWith('/emails', { params: { limit: 25, offset: 0 } })
  })

  it('maps filters to query params', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    store.filters = { ...store.filters, q: ' invoice ', unreadOnly: true, attachmentsOnly: true }
    await store.load()
    expect(get).toHaveBeenCalledWith('/emails', {
      params: { limit: 25, offset: 0, q: 'invoice', is_read: false, has_attachments: true },
    })
  })

  it('maps sender, category, priority and dates to query params', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    store.filters = {
      ...store.filters,
      sender: ' olena ',
      category: 'unclassified',
      priority: 'High',
      from: '05.03.2026',
      to: '12/03/2026',
    }
    await store.load()
    expect(get).toHaveBeenCalledWith('/emails', {
      params: {
        limit: 25,
        offset: 0,
        sender: 'olena',
        category: 'unclassified',
        priority: 'High',
        received_from: '2026-03-05',
        received_to: '2026-03-12',
      },
    })
  })

  it('asks only for spam when the spam filter is on', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    store.filters.spamOnly = true
    await store.load()
    expect(get).toHaveBeenCalledWith('/emails', { params: { limit: 25, offset: 0, spam: 'only' } })
    expect(store.hasFilters).toBe(true)
  })

  it('ignores invalid dates', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    store.filters = { ...store.filters, from: '31.02.2026', to: 'tomorrow' }
    await store.load()
    expect(get).toHaveBeenCalledWith('/emails', { params: { limit: 25, offset: 0 } })
  })

  it('reports active filters and resets them', () => {
    const store = useEmailsStore()
    expect(store.hasFilters).toBe(false)
    store.filters.category = 'Work'
    expect(store.hasFilters).toBe(true)
    store.resetFilters()
    expect(store.hasFilters).toBe(false)
    expect(store.filters.category).toBe('')
  })

  it('removes an email from the list after its spam flag changes', async () => {
    get.mockResolvedValue({ data: { items: [email('1'), email('2')], total: 2, limit: 25, offset: 0 } })
    vi.mocked(api.patch).mockResolvedValue({ data: {} })
    const store = useEmailsStore()
    await store.load()
    store.select('1')
    await store.setSpam('1', false)
    expect(api.patch).toHaveBeenCalledWith('/emails/1/spam', { is_spam: false })
    expect(store.items.map((e) => e.id)).toEqual(['2'])
    expect(store.total).toBe(1)
    expect(store.selectedId).toBeNull()
  })

  it('classifies in a batch and reloads the current page', async () => {
    get.mockResolvedValue({ data: { items: [email('1')], total: 30, limit: 25, offset: 25 } })
    const result = { classified: 20, failed: 0, remaining: 5, stopped_by_limit: false }
    post.mockResolvedValue({ data: result })
    const store = useEmailsStore()
    await store.load(2)
    get.mockClear()
    expect(await store.classifyBatch()).toEqual(result)
    expect(post).toHaveBeenCalledWith('/emails/classify-batch')
    expect(get).toHaveBeenCalledWith('/emails', { params: { limit: 25, offset: 25 } })
  })

  it('sends the edited subject with drafts and replies', async () => {
    post.mockResolvedValue({ data: {} })
    const store = useEmailsStore()
    await store.saveDraft('1', 'Hi', 'New topic')
    await store.sendReply('1', 'Hi', 'New topic')
    expect(post).toHaveBeenNthCalledWith(1, '/emails/1/draft', { body: 'Hi', subject: 'New topic' })
    expect(post).toHaveBeenNthCalledWith(2, '/emails/1/send', { body: 'Hi', subject: 'New topic', confirm: true })
  })

  it('replaces the list with the requested page', async () => {
    get.mockResolvedValueOnce({ data: { items: [email('1')], total: 30, limit: 25, offset: 0 } })
    get.mockResolvedValueOnce({ data: { items: [email('2')], total: 30, limit: 25, offset: 25 } })
    const store = useEmailsStore()
    await store.load()
    expect(store.pages).toBe(2)
    await store.load(2)
    expect(store.items.map((e) => e.id)).toEqual(['2'])
    expect(store.page).toBe(2)
    expect(get).toHaveBeenLastCalledWith('/emails', { params: { limit: 25, offset: 25 } })
  })

  it('stores an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('boom'))
    const store = useEmailsStore()
    await store.load()
    expect(store.error).toBe('Could not load your mail.')
    expect(store.loading).toBe(false)
  })

  it('ignores a stale response', async () => {
    let resolveFirst: (v: unknown) => void = () => {}
    get.mockReturnValueOnce(new Promise((r) => (resolveFirst = r)))
    get.mockResolvedValueOnce({ data: { items: [email('new')], total: 1, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    const first = store.load()
    await store.load()
    resolveFirst({ data: { items: [email('old')], total: 1, limit: 25, offset: 0 } })
    await first
    expect(store.items.map((e) => e.id)).toEqual(['new'])
  })

  it('clears the selection when the email disappears', async () => {
    get.mockResolvedValueOnce({ data: { items: [email('1')], total: 1, limit: 25, offset: 0 } })
    get.mockResolvedValueOnce({ data: { items: [], total: 0, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    await store.load()
    store.select('1')
    expect(store.selected?.id).toBe('1')
    await store.load()
    expect(store.selectedId).toBeNull()
  })

  it('syncs and reloads', async () => {
    post.mockResolvedValue({ data: { created: 3 } })
    get.mockResolvedValue({ data: { items: [email('1')], total: 1, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    expect(await store.sync()).toBe(3)
    expect(post).toHaveBeenCalledWith('/emails/sync')
    expect(store.items).toHaveLength(1)
    expect(store.syncing).toBe(false)
  })

  it('stores summary and classification on the email', async () => {
    get.mockResolvedValue({ data: { items: [email('1')], total: 1, limit: 25, offset: 0 } })
    const store = useEmailsStore()
    await store.load()
    post.mockResolvedValueOnce({ data: { summary: 'Short.' } })
    await store.summarize('1')
    post.mockResolvedValueOnce({ data: { category: 'Work', priority: 'High', is_manual: false } })
    await store.classify('1')
    expect(store.items[0]).toMatchObject({ summary: 'Short.', category: 'Work', priority: 'High' })
    expect(post).toHaveBeenCalledWith('/emails/1/summary')
    expect(post).toHaveBeenCalledWith('/emails/1/classify')
  })

  it('generates a reply, saves a draft and sends only with confirmation', async () => {
    const store = useEmailsStore()
    post.mockResolvedValueOnce({ data: { reply: 'Hello' } })
    expect(await store.generateReply('1', 'formal')).toBe('Hello')
    post.mockResolvedValue({ data: {} })
    await store.saveDraft('1', 'Hello', 'Re: Report')
    await store.sendReply('1', 'Hello', 'Re: Report')
    expect(post).toHaveBeenCalledWith('/emails/1/reply', { style: 'formal' })
    expect(post).toHaveBeenCalledWith('/emails/1/draft', { body: 'Hello', subject: 'Re: Report' })
    expect(post).toHaveBeenCalledWith('/emails/1/send', { body: 'Hello', subject: 'Re: Report', confirm: true })
  })

  it('returns task suggestions for an email', async () => {
    const suggestion = { title: 'Send report', description: null, priority: 'high', due_date: null }
    post.mockResolvedValueOnce({ data: { suggestions: [suggestion] } })
    const store = useEmailsStore()
    expect(await store.extractTasks('1')).toEqual([suggestion])
    expect(post).toHaveBeenCalledWith('/emails/1/extract-tasks')
  })
})
