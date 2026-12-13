import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import type { ConnectedAccount, SyncSchedule } from '../types/gmail'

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

  async function saveSync(id: string, syncSchedule: SyncSchedule, autoScan: boolean) {
    const { data } = await api.patch<ConnectedAccount>(`/gmail/accounts/${id}`, {
      sync_schedule: syncSchedule,
      auto_scan: autoScan,
    })
    accounts.value = accounts.value.map((account) => (account.id === id ? data : account))
  }

  async function disconnect(id: string) {
    await api.delete(`/gmail/accounts/${id}`)
    accounts.value = accounts.value.filter((a) => a.id !== id)
  }

  return { accounts, load, authorizeUrl, saveSync, disconnect }
})
