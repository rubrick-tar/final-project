import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { CsvImportResult } from '../types/imports'
import type { SaleRecord, SaleRecordPage } from '../types/sales'

export const PAGE_SIZE = 50

export const useSalesStore = defineStore('sales', () => {
  const records = ref<SaleRecord[]>([])
  const total = ref(0)
  const query = ref('')
  const offset = ref(0)
  const loading = ref(false)
  const error = ref('')

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await api.get<SaleRecordPage>('/sales-records', {
        params: { q: query.value.trim() || undefined, limit: PAGE_SIZE, offset: offset.value },
      })
      records.value = data.items
      total.value = data.total
    } catch (e) {
      error.value = getErrorMessage(e, 'Could not load the sales registry.')
    } finally {
      loading.value = false
    }
  }

  async function search(text: string) {
    query.value = text
    offset.value = 0
    await load()
  }

  async function goTo(next: number) {
    offset.value = Math.max(0, next)
    await load()
  }

  async function importCsv(content: string, dryRun: boolean) {
    const { data } = await api.post<CsvImportResult>('/sales-records/import', { content, dry_run: dryRun })
    if (!dryRun) {
      offset.value = 0
      await load()
    }
    return data
  }

  async function remove(id: string) {
    await api.delete(`/sales-records/${id}`)
    records.value = records.value.filter((record) => record.id !== id)
    total.value = Math.max(0, total.value - 1)
  }

  return { records, total, query, offset, loading, error, load, search, goTo, importCsv, remove }
})
