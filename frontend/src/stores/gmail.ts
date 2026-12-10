import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import type { ConnectedAccount } from '../types/gmail'

export const useGmailStore = defineStore('gmail', () => {
  const accounts = ref<ConnectedAccount[]>([])

  async function load() {
    const { data } = await api.get<ConnectedAccount[]>('/gmail/accounts')
    accounts.value = data
  }

  async function authorizeUrl() {
    const { data } = await api.get<{ authorize_url: string }>('/gmail/connect')
    return data.authorize_url
  }

  async function disconnect(id: string) {
    await api.delete(`/gmail/accounts/${id}`)
    accounts.value = accounts.value.filter((a) => a.id !== id)
  }

  return { accounts, load, authorizeUrl, disconnect }
})
