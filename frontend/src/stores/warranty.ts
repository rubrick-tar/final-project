import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { CsvImportResult } from '../types/imports'
import type { WarrantyRule } from '../types/warranty'

const byProduct = (a: WarrantyRule, b: WarrantyRule) => a.product.localeCompare(b.product)

export function filterRules(rules: WarrantyRule[], query: string, minMonths: number | null, maxMonths: number | null) {
  const text = query.trim().toLowerCase()
  return rules.filter(
    (rule) =>
      (!text || rule.product.toLowerCase().includes(text)) &&
      (minMonths === null || rule.months >= minMonths) &&
      (maxMonths === null || rule.months <= maxMonths),
  )
}

export const useWarrantyStore = defineStore('warranty', () => {
  const rules = ref<WarrantyRule[]>([])
  const loading = ref(false)
  const error = ref('')

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await api.get<WarrantyRule[]>('/warranty-rules')
      rules.value = data
    } catch (e) {
      error.value = getErrorMessage(e, 'Could not load warranty rules.')
    } finally {
      loading.value = false
    }
  }

  async function add(product: string, months: number) {
    const { data } = await api.post<WarrantyRule>('/warranty-rules', { product, months })
    rules.value = [...rules.value, data].sort(byProduct)
  }

  async function update(id: string, product: string, months: number) {
    const { data } = await api.put<WarrantyRule>(`/warranty-rules/${id}`, { product, months })
    rules.value = rules.value.map((rule) => (rule.id === id ? data : rule)).sort(byProduct)
  }

  async function remove(id: string) {
    await api.delete(`/warranty-rules/${id}`)
    rules.value = rules.value.filter((rule) => rule.id !== id)
  }

  async function importCsv(content: string, dryRun: boolean) {
    const { data } = await api.post<CsvImportResult>('/warranty-rules/import', { content, dry_run: dryRun })
    if (!dryRun) await load()
    return data
  }

  return { rules, loading, error, load, add, update, remove, importCsv }
})
