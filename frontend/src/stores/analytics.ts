import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { AgentStats, EmailStats, TaskStats } from '../types/analytics'

export const useAnalyticsStore = defineStore('analytics', () => {
  const tasks = ref<TaskStats | null>(null)
  const emails = ref<EmailStats | null>(null)
  const agent = ref<AgentStats | null>(null)
  const loading = ref(false)
  const errors = ref({ tasks: '', emails: '', agent: '' })

  async function fetch<T>(key: 'tasks' | 'emails' | 'agent', path: string, message: string): Promise<T | null> {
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
    const [taskStats, emailStats, agentStats] = await Promise.all([
      fetch<TaskStats>('tasks', '/analytics/tasks', 'Could not load task statistics.'),
      fetch<EmailStats>('emails', '/analytics/emails', 'Could not load inbox statistics.'),
      fetch<AgentStats>('agent', '/analytics/agent', 'Could not load assistant statistics.'),
    ])
    if (taskStats) tasks.value = taskStats
    if (emailStats) emails.value = emailStats
    if (agentStats) agent.value = agentStats
    loading.value = false
  }

  return { tasks, emails, agent, loading, errors, load }
})
