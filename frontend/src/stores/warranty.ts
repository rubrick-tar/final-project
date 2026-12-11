import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { WarrantyRule } from '../types/warranty'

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
    rules.value = [...rules.value, data].sort((a, b) => a.product.localeCompare(b.product))
  }

  async function remove(id: string) {
    await api.delete(`/warranty-rules/${id}`)
    rules.value = rules.value.filter((rule) => rule.id !== id)
  }

  return { rules, loading, error, load, add, remove }
})
