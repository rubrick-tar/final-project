import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { FollowUp } from '../types/followup'

export const useFollowUpsStore = defineStore('followups', () => {
  const items = ref<FollowUp[]>([])
  const loading = ref(false)
  const error = ref('')

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await api.get<FollowUp[]>('/follow-ups')
      items.value = data
    } catch (e) {
      error.value = getErrorMessage(e, 'Could not load follow-ups.')
    } finally {
      loading.value = false
    }
  }

  async function resolve(id: string) {
    await api.post(`/follow-ups/${id}/resolve`)
    items.value = items.value.filter((item) => item.id !== id)
  }

  return { items, loading, error, load, resolve }
})
