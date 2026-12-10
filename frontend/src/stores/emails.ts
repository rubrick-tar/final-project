import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { Email, EmailFilters, EmailPage } from '../types/email'

export const PAGE_SIZE = 25

export const useEmailsStore = defineStore('emails', () => {
  const items = ref<Email[]>([])
  const total = ref(0)
  const loading = ref(false)
  const syncing = ref(false)
  const error = ref('')
  const filters = ref<EmailFilters>({ q: '', unreadOnly: false, attachmentsOnly: false })
  const selectedId = ref<string | null>(null)
  let requestId = 0

  const selected = computed(() => items.value.find((e) => e.id === selectedId.value) ?? null)
  const hasMore = computed(() => items.value.length < total.value)

  function params(offset: number) {
    const f = filters.value
    const p: Record<string, string | number | boolean> = { limit: PAGE_SIZE, offset }
    if (f.q.trim()) p.q = f.q.trim()
    if (f.unreadOnly) p.is_read = false
    if (f.attachmentsOnly) p.has_attachments = true
    return p
  }

  async function load(append = false) {
    const id = ++requestId
    loading.value = true
    error.value = ''
    try {
      const offset = append ? items.value.length : 0
      const { data } = await api.get<EmailPage>('/emails', { params: params(offset) })
      if (id !== requestId) return
      items.value = append ? [...items.value, ...data.items] : data.items
      total.value = data.total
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

  return { items, total, loading, syncing, error, filters, selectedId, selected, hasMore, load, sync, select }
})
