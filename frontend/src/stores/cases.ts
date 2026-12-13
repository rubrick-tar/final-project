import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { CaseChanges, CaseDetail, CaseFilters, CasePage, CaseStats, RmaCase, ScanResult } from '../types/case'

export const CASE_PAGE_SIZE = 20

const emptyFilters = (): CaseFilters => ({ q: '', caseType: '', status: '' })

export const useCasesStore = defineStore('cases', () => {
  const items = ref<RmaCase[]>([])
  const total = ref(0)
  const page = ref(1)
  const loading = ref(false)
  const error = ref('')
  const filters = ref<CaseFilters>(emptyFilters())
  const scanning = ref(false)
  const stats = ref<CaseStats | null>(null)
  const statsLoading = ref(false)
  const statsError = ref('')
  const detail = ref<CaseDetail | null>(null)
  const detailLoading = ref(false)
  const detailError = ref('')
  let requestId = 0

  const hasFilters = computed(() => JSON.stringify(filters.value) !== JSON.stringify(emptyFilters()))

  function resetFilters() {
    filters.value = emptyFilters()
  }

  async function load(target = 1) {
    const id = ++requestId
    loading.value = true
    error.value = ''
    try {
      const f = filters.value
      const params: Record<string, string | number> = { limit: CASE_PAGE_SIZE, offset: (target - 1) * CASE_PAGE_SIZE }
      if (f.q.trim()) params.q = f.q.trim()
      if (f.caseType) params.case_type = f.caseType
      if (f.status) params.status = f.status
      const { data } = await api.get<CasePage>('/cases', { params })
      if (id !== requestId) return
      items.value = data.items
      total.value = data.total
      page.value = target
    } catch (e) {
      if (id !== requestId) return
      error.value = getErrorMessage(e, 'Could not load cases.')
    } finally {
      if (id === requestId) loading.value = false
    }
  }

  async function loadStats() {
    statsLoading.value = true
    statsError.value = ''
    try {
      const { data } = await api.get<CaseStats>('/cases/stats')
      stats.value = data
    } catch (e) {
      statsError.value = getErrorMessage(e, 'Could not load case statistics.')
    } finally {
      statsLoading.value = false
    }
  }

  async function loadDetail(id: string) {
    detailLoading.value = true
    detailError.value = ''
    detail.value = null
    try {
      const { data } = await api.get<CaseDetail>(`/cases/${id}`)
      detail.value = data
    } catch (e) {
      detailError.value = getErrorMessage(e, 'Could not load this case.')
    } finally {
      detailLoading.value = false
    }
  }

  async function setStatus(id: string, status: string) {
    const { data } = await api.patch<RmaCase>(`/cases/${id}/status`, { status })
    items.value = items.value.map((item) => (item.id === id ? data : item))
    if (detail.value?.id === id) detail.value = { ...detail.value, ...data }
  }

  async function updateCase(id: string, changes: CaseChanges) {
    const { data } = await api.patch<RmaCase>(`/cases/${id}`, changes)
    items.value = items.value.map((item) => (item.id === id ? data : item))
    const { data: fresh } = await api.get<CaseDetail>(`/cases/${id}`)
    detail.value = fresh
  }

  async function scan() {
    scanning.value = true
    try {
      const { data } = await api.post<ScanResult>('/cases/scan')
      await load(1)
      return data
    } finally {
      scanning.value = false
    }
  }

  return {
    items,
    total,
    page,
    loading,
    error,
    filters,
    scanning,
    stats,
    statsLoading,
    statsError,
    detail,
    detailLoading,
    detailError,
    hasFilters,
    resetFilters,
    load,
    loadStats,
    loadDetail,
    setStatus,
    updateCase,
    scan,
  }
})
