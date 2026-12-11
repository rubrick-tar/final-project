<script setup lang="ts">
import { computed, onMounted } from 'vue'
import BarList from '../components/BarList.vue'
import { useAnalyticsStore } from '../stores/analytics'

const store = useAnalyticsStore()

const statusLabels: Record<string, string> = { todo: 'To do', in_progress: 'In progress', done: 'Done' }

function bars(values: Record<string, number> | undefined, labels: Record<string, string> = {}) {
  return Object.entries(values ?? {}).map(([key, value]) => ({ label: labels[key] ?? key[0].toUpperCase() + key.slice(1), value }))
}

const taskCards = computed(() => [
  { label: 'Tasks', value: store.tasks?.total ?? 0 },
  { label: 'Overdue', value: store.tasks?.overdue ?? 0, alert: true },
])
const emailCards = computed(() => [
  { label: 'In inbox', value: store.emails?.total ?? 0 },
  { label: 'Unread', value: store.emails?.unread ?? 0 },
  { label: 'Last 30 days', value: store.emails?.last_30_days ?? 0 },
  { label: 'Unclassified', value: store.emails?.unclassified ?? 0 },
  { label: 'Spam', value: store.emails?.spam ?? 0 },
])
const agentCards = computed(() => {
  const data = store.agent
  if (!data) return []
  return [
    { label: 'Requests', value: String(data.runs) },
    { label: 'Failed', value: `${Math.round(data.error_rate * 100)}%` },
    { label: 'Avg response', value: data.avg_duration_ms === null ? '—' : `${(data.avg_duration_ms / 1000).toFixed(1)} s` },
  ]
})

onMounted(store.load)
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Analytics</h1>

    <div class="mt-6 grid gap-4 min-[60rem]:grid-cols-2">
      <div class="rounded-card bg-paper-2 p-4">
        <h2 class="text-sm font-semibold text-ink">Tasks</h2>
        <div v-if="store.loading && !store.tasks" class="mt-3 h-32 animate-pulse rounded-card bg-paper-3" aria-label="Loading task statistics" />
        <div v-else-if="store.errors.tasks && !store.tasks" class="mt-3 text-sm">
          <p role="alert" class="text-error">{{ store.errors.tasks }}</p>
          <button type="button" class="mt-2 font-semibold text-accent-deep underline" @click="store.load">Try again</button>
        </div>
        <p v-else-if="!store.tasks?.total" class="mt-3 text-sm text-muted">No tasks yet.</p>
        <template v-else>
          <dl class="mt-3 grid grid-cols-2 gap-4">
            <div v-for="card in taskCards" :key="card.label">
              <dt class="text-sm text-ink-2">{{ card.label }}</dt>
              <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums" :class="card.alert && card.value ? 'text-error' : 'text-ink'">{{ card.value }}</dd>
            </div>
          </dl>
          <h3 class="mt-5 text-sm text-ink-2">By status</h3>
          <BarList class="mt-2" :items="bars(store.tasks.by_status, statusLabels)" />
          <h3 class="mt-5 text-sm text-ink-2">By priority</h3>
          <BarList class="mt-2" :items="bars(store.tasks.by_priority)" />
        </template>
      </div>

      <div class="rounded-card bg-paper-2 p-4">
        <h2 class="text-sm font-semibold text-ink">Inbox</h2>
        <div v-if="store.loading && !store.emails" class="mt-3 h-32 animate-pulse rounded-card bg-paper-3" aria-label="Loading inbox statistics" />
        <div v-else-if="store.errors.emails && !store.emails" class="mt-3 text-sm">
          <p role="alert" class="text-error">{{ store.errors.emails }}</p>
          <button type="button" class="mt-2 font-semibold text-accent-deep underline" @click="store.load">Try again</button>
        </div>
        <p v-else-if="!store.emails?.total && !store.emails?.spam" class="mt-3 text-sm text-muted">No emails yet. Sync your inbox first.</p>
        <template v-else>
          <dl class="mt-3 grid grid-cols-3 gap-4">
            <div v-for="card in emailCards" :key="card.label">
              <dt class="text-sm text-ink-2">{{ card.label }}</dt>
              <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums text-ink">{{ card.value }}</dd>
            </div>
          </dl>
          <h3 class="mt-5 text-sm text-ink-2">By category</h3>
          <BarList class="mt-2" :items="bars(store.emails?.by_category)" />
          <h3 class="mt-5 text-sm text-ink-2">By priority</h3>
          <BarList class="mt-2" :items="bars(store.emails?.by_priority)" />
        </template>
      </div>
    </div>

    <div class="mt-4 rounded-card bg-paper-2 p-4">
      <h2 class="text-sm font-semibold text-ink">Assistant</h2>
      <div v-if="store.loading && !store.agent" class="mt-3 h-12 animate-pulse rounded-card bg-paper-3" aria-label="Loading assistant statistics" />
      <div v-else-if="store.errors.agent && !store.agent" class="mt-3 text-sm">
        <p role="alert" class="text-error">{{ store.errors.agent }}</p>
        <button type="button" class="mt-2 font-semibold text-accent-deep underline" @click="store.load">Try again</button>
      </div>
      <p v-else-if="!store.agent?.runs" class="mt-3 text-sm text-muted">No assistant requests yet.</p>
      <dl v-else class="mt-3 grid grid-cols-3 gap-4">
        <div v-for="card in agentCards" :key="card.label">
          <dt class="text-sm text-ink-2">{{ card.label }}</dt>
          <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums" :class="card.label === 'Failed' && store.agent.errors ? 'text-error' : 'text-ink'">{{ card.value }}</dd>
        </div>
      </dl>
    </div>
  </section>
</template>
