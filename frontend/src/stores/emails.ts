import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { fromInputDay } from '../services/dates'
import { getErrorMessage } from '../services/errors'
import type { ClassifyBatchResult, Email, EmailFilters, EmailPage, ReplyStyle } from '../types/email'
import type { TaskSuggestion } from '../types/task'

export const PAGE_SIZE = 25

const emptyFilters = (): EmailFilters => ({
  q: '',
  unreadOnly: false,
  attachmentsOnly: false,
  spamOnly: false,
  sender: '',
  category: '',
  priority: '',
  from: '',
  to: '',
})

export const useEmailsStore = defineStore('emails', () => {
  const items = ref<Email[]>([])
  const total = ref(0)
  const page = ref(1)
  const loading = ref(false)
  const syncing = ref(false)
  const error = ref('')
  const filters = ref<EmailFilters>(emptyFilters())
  const selectedId = ref<string | null>(null)
  let requestId = 0

  const selected = computed(() => items.value.find((e) => e.id === selectedId.value) ?? null)
  const pages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))

  function params(offset: number) {
    const f = filters.value
    const p: Record<string, string | number | boolean> = { limit: PAGE_SIZE, offset }
    if (f.q.trim()) p.q = f.q.trim()
    if (f.unreadOnly) p.is_read = false
    if (f.attachmentsOnly) p.has_attachments = true
    if (f.spamOnly) p.spam = 'only'
    if (f.sender.trim()) p.sender = f.sender.trim()
    if (f.category) p.category = f.category
    if (f.priority) p.priority = f.priority
    const from = fromInputDay(f.from)
    const to = fromInputDay(f.to)
    if (from) p.received_from = from
    if (to) p.received_to = to
    return p
  }

  const hasFilters = computed(() => JSON.stringify(filters.value) !== JSON.stringify(emptyFilters()))

  function resetFilters() {
    filters.value = emptyFilters()
  }

  async function load(target = 1) {
    const id = ++requestId
    loading.value = true
    error.value = ''
    try {
      const offset = (target - 1) * PAGE_SIZE
      const { data } = await api.get<EmailPage>('/emails', { params: params(offset) })
      if (id !== requestId) return
      items.value = data.items
      total.value = data.total
      page.value = target
      if (!items.value.some((e) => e.id === selectedId.value)) selectedId.value = null
    } catch (e) {
      if (id !== requestId) return
      error.value = getErrorMessage(e, 'Could not load your mail.')
    } finally {
      if (id === requestId) loading.value = false
    }
  }

  async function sync() {
    syncing.value = true
    try {
      const { data } = await api.post<{ created: number }>('/emails/sync')
      await load()
      return data.created
    } finally {
      syncing.value = false
    }
  }

  function select(id: string | null) {
    selectedId.value = id
  }

  function update(id: string, changes: Partial<Email>) {
    const item = items.value.find((e) => e.id === id)
    if (item) Object.assign(item, changes)
  }

  async function summarize(id: string) {
    const { data } = await api.post<{ summary: string }>(`/emails/${id}/summary`)
    update(id, data)
  }

  async function setSpam(id: string, isSpam: boolean) {
    await api.patch(`/emails/${id}/spam`, { is_spam: isSpam })
    const before = items.value.length
    items.value = items.value.filter((e) => e.id !== id)
    total.value = Math.max(0, total.value - (before - items.value.length))
    if (selectedId.value === id) selectedId.value = null
  }

  async function classify(id: string) {
    const { data } = await api.post<Pick<Email, 'category' | 'priority'>>(`/emails/${id}/classify`)
    update(id, { category: data.category, priority: data.priority })
  }

  async function classifyBatch() {
    const { data } = await api.post<ClassifyBatchResult>('/emails/classify-batch')
    await load(page.value)
    return data
  }

  async function generateReply(id: string, style: ReplyStyle) {
    const { data } = await api.post<{ reply: string }>(`/emails/${id}/reply`, { style })
    return data.reply
  }

  async function extractTasks(id: string) {
    const { data } = await api.post<{ suggestions: TaskSuggestion[] }>(`/emails/${id}/extract-tasks`)
    return data.suggestions
  }

  async function saveDraft(id: string, body: string, subject: string) {
    await api.post(`/emails/${id}/draft`, { body, subject })
  }

  async function sendReply(id: string, body: string, subject: string) {
    await api.post(`/emails/${id}/send`, { body, subject, confirm: true })
  }

  return {
    items,
    total,
    page,
    pages,
    loading,
    syncing,
    error,
    filters,
    hasFilters,
    resetFilters,
    selectedId,
    selected,
    load,
    sync,
    select,
    summarize,
    setSpam,
    classifyBatch,
    classify,
    generateReply,
    extractTasks,
    saveDraft,
    sendReply,
  }
})
