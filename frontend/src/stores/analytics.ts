import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { AgentStats, EmailStats } from '../types/analytics'

export const useAnalyticsStore = defineStore('analytics', () => {
  const emails = ref<EmailStats | null>(null)
  const agent = ref<AgentStats | null>(null)
  const loading = ref(false)
  const errors = ref({ emails: '', agent: '' })

  async function fetch<T>(key: 'emails' | 'agent', path: string, message: string): Promise<T | null> {
    try {
      const { data } = await api.get<T>(path)
      errors.value[key] = ''
      return data
    } catch (e) {
      errors.value[key] = getErrorMessage(e, message)
      return null
    }
  }

  async function load() {
    loading.value = true
    const [emailStats, agentStats] = await Promise.all([
      fetch<EmailStats>('emails', '/analytics/emails', 'Could not load inbox statistics.'),
      fetch<AgentStats>('agent', '/analytics/agent', 'Could not load assistant statistics.'),
    ])
    if (emailStats) emails.value = emailStats
    if (agentStats) agent.value = agentStats
    loading.value = false
  }

  return { emails, agent, loading, errors, load }
})
