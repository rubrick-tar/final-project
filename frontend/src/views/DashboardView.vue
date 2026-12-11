<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import { useCasesStore } from '../stores/cases'
import { WARRANTY_STATUSES } from '../types/case'

interface AgentStats {
  runs: number
  errors: number
  error_rate: number
  avg_duration_ms: number | null
}

const cases = useCasesStore()

const counters = computed(() => {
  const data = cases.stats
  if (!data) return []
  return [
    { label: 'All cases', value: data.total, to: '/cases' },
    { label: 'New', value: data.by_status['New'] ?? 0, to: '/cases' },
    { label: 'Waiting for information', value: data.by_status['Waiting for Information'] ?? 0, to: '/cases' },
    { label: 'Under review', value: data.by_status['Under Review'] ?? 0, to: '/cases' },
    { label: 'In repair', value: data.by_status['In Repair'] ?? 0, to: '/cases' },
    { label: 'Resolved', value: data.by_status['Resolved'] ?? 0, to: '/cases' },
  ]
})

const warranty = computed(() => WARRANTY_STATUSES.map((label) => ({ label, value: cases.stats?.by_warranty[label] ?? 0 })))

const agentStats = ref<AgentStats | null>(null)
const agentLoading = ref(false)
const agentError = ref('')

async function loadAgentStats() {
  agentLoading.value = true
  agentError.value = ''
  try {
    agentStats.value = (await api.get<AgentStats>('/analytics/agent')).data
  } catch (e) {
    agentError.value = getErrorMessage(e, 'Could not load assistant stats.')
  } finally {
    agentLoading.value = false
  }
}

const agentCards = computed(() => {
  const data = agentStats.value
  if (!data) return []
  return [
    { label: 'Requests', value: String(data.runs) },
    { label: 'Failed', value: `${Math.round(data.error_rate * 100)}%` },
    { label: 'Avg response', value: data.avg_duration_ms === null ? '—' : `${(data.avg_duration_ms / 1000).toFixed(1)} s` },
  ]
})

function reload() {
  cases.loadStats()
  cases.load(1)
  loadAgentStats()
}

onMounted(reload)
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Dashboard</h1>
    <p class="mt-1 text-sm text-ink-2">Warranty and return cases at a glance.</p>

    <div v-if="cases.statsLoading && !cases.stats" class="mt-4 space-y-4" aria-label="Loading dashboard">
      <div class="grid grid-cols-2 gap-4 min-[60rem]:grid-cols-6">
        <Skeleton v-for="n in 6" :key="n" height="5rem" borderRadius="16px" />
      </div>
      <Skeleton height="10rem" borderRadius="16px" />
    </div>

    <div v-else-if="cases.statsError && !cases.stats" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load the dashboard</h2>
      <Message severity="error" size="small" variant="simple" class="mt-1">{{ cases.statsError }}</Message>
      <Button class="mt-4" label="Try again" :loading="cases.statsLoading" @click="reload" />
    </div>

    <div v-else-if="!cases.stats?.total" class="py-12 text-center">
      <h2 class="text-lg font-semibold text-ink">No cases yet</h2>
      <p class="mt-1 text-sm text-ink-2">
        Sync your inbox, then open <RouterLink to="/cases" class="font-semibold text-accent-deep underline">Cases</RouterLink> and scan new emails.
      </p>
    </div>

    <div v-else class="mt-4 space-y-4">
      <dl class="grid grid-cols-2 gap-4 min-[60rem]:grid-cols-6">
        <Card v-for="counter in counters" :key="counter.label">
          <template #content>
            <dt class="text-sm text-ink-2">{{ counter.label }}</dt>
            <dd class="mt-1 text-3xl font-semibold tracking-tight tabular-nums text-ink">{{ counter.value }}</dd>
          </template>
        </Card>
      </dl>

      <div class="grid gap-4 min-[60rem]:grid-cols-2">
        <Card>
          <template #title>Needs attention</template>
          <template #content>
            <p class="text-3xl font-semibold tracking-tight tabular-nums text-ink">{{ cases.stats.needs_attention }}</p>
            <p class="mt-1 text-sm text-ink-2">Cases that are new or under review.</p>
            <ul v-if="cases.items.length" class="mt-3">
              <li v-for="item in cases.items.slice(0, 5)" :key="item.id" class="flex items-baseline justify-between gap-3 border-b border-rule py-2 text-sm last:border-0">
                <RouterLink :to="`/cases/${item.id}`" class="min-w-0 truncate font-semibold text-accent hover:underline">
                  #{{ item.number }} {{ item.customer_name || item.customer_email || 'Unknown' }}
                </RouterLink>
                <span class="shrink-0 text-muted">{{ item.status }}</span>
              </li>
            </ul>
            <RouterLink to="/cases" class="mt-3 inline-block text-sm font-semibold text-accent-deep underline">Open Cases</RouterLink>
          </template>
        </Card>

        <Card>
          <template #title>Warranty check</template>
          <template #content>
            <ul>
              <li v-for="item in warranty" :key="item.label" class="flex items-baseline justify-between gap-3 border-b border-rule py-2 text-sm last:border-0">
                <span class="text-ink-2">{{ item.label }}</span>
                <span class="font-semibold tabular-nums text-ink">{{ item.value }}</span>
              </li>
            </ul>
            <p class="mt-3 text-xs text-muted">A preliminary automatic check. The final decision is always yours.</p>
          </template>
        </Card>
      </div>
    </div>

    <Card class="mt-4">
      <template #title>Assistant</template>
      <template #content>
      <Skeleton v-if="agentLoading && !agentStats" height="3rem" borderRadius="16px" aria-label="Loading assistant stats" />
      <div v-else-if="agentError" class="text-sm">
        <Message severity="error" size="small" variant="simple">{{ agentError }}</Message>
        <Button class="mt-2" label="Try again" severity="secondary" variant="text" @click="loadAgentStats" />
      </div>
      <p v-else-if="!agentStats?.runs" class="text-sm text-muted">
        No assistant requests yet. Ask something in <RouterLink to="/assistant" class="font-semibold text-accent-deep underline">Assistant</RouterLink>.
      </p>
      <dl v-else class="grid grid-cols-3 gap-4">
        <div v-for="card in agentCards" :key="card.label">
          <dt class="text-sm text-ink-2">{{ card.label }}</dt>
          <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums" :class="card.label === 'Failed' && agentStats.errors ? 'text-error' : 'text-ink'">
            {{ card.value }}
          </dd>
        </div>
      </dl>
      </template>
    </Card>
  </section>
</template>
