<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import PillButton from '../components/PillButton.vue'
import { api } from '../services/api'
import { dayOf, formatDay, isOverdue, localDay } from '../services/dates'
import { getErrorMessage } from '../services/errors'
import { useFollowUpsStore } from '../stores/followups'
import { useTasksStore } from '../stores/tasks'
import type { Task } from '../types/task'

const WINDOW_DAYS = 7

interface AgentStats {
  runs: number
  errors: number
  error_rate: number
  avg_duration_ms: number | null
}

const tasks = useTasksStore()
const followUps = useFollowUpsStore()

const today = computed(() => localDay(new Date()))
const horizon = computed(() => localDay(new Date(Date.now() + WINDOW_DAYS * 86_400_000)))
const open = computed(() => tasks.items.filter((task) => task.status !== 'done' && dayOf(task)))
const byDay = (a: Task, b: Task) => dayOf(a).localeCompare(dayOf(b))

const overdue = computed(() => tasks.items.filter(isOverdue).sort(byDay))
const dueToday = computed(() => open.value.filter((task) => dayOf(task) === today.value))
const upcoming = computed(() =>
  open.value.filter((task) => dayOf(task) > today.value && dayOf(task) <= horizon.value).sort(byDay),
)

const stats = computed(() => [
  { label: 'To do', value: tasks.items.filter((task) => task.status === 'todo').length },
  { label: 'In progress', value: tasks.items.filter((task) => task.status === 'in_progress').length },
  { label: 'Done', value: tasks.items.filter((task) => task.status === 'done').length },
  { label: 'Overdue', value: overdue.value.length },
  { label: 'Follow-ups', value: followUps.items.length },
])

const reminders = computed(() => [
  { label: 'Overdue', tasks: overdue.value, tone: 'text-error' },
  { label: 'Today', tasks: dueToday.value, tone: 'text-accent-deep' },
  { label: `Next ${WINDOW_DAYS} days`, tasks: upcoming.value, tone: 'text-ink-2' },
])

const nextDeadlines = computed(() => [...dueToday.value, ...upcoming.value].slice(0, 5))
const hasReminders = computed(() => reminders.value.some((group) => group.tasks.length))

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
  tasks.load()
  followUps.load()
  loadAgentStats()
}

onMounted(reload)
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Dashboard</h1>
    <p class="mt-1 text-sm text-ink-2">Your tasks and deadlines at a glance.</p>

    <div v-if="tasks.loading && !tasks.items.length" class="mt-4 animate-pulse space-y-4" aria-label="Loading dashboard">
      <div class="grid grid-cols-2 gap-4 min-[60rem]:grid-cols-5">
        <div v-for="n in 5" :key="n" class="h-20 rounded-card bg-paper-2" />
      </div>
      <div class="h-40 rounded-card bg-paper-2" />
    </div>

    <div v-else-if="tasks.error && !tasks.items.length" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load the dashboard</h2>
      <p role="alert" class="mt-1 text-sm text-error">{{ tasks.error }}</p>
      <PillButton class="mt-4" :loading="tasks.loading" @click="reload">Try again</PillButton>
    </div>

    <div v-else-if="!tasks.items.length && !followUps.items.length" class="py-12 text-center">
      <h2 class="text-lg font-semibold text-ink">Nothing to show yet</h2>
      <p class="mt-1 text-sm text-ink-2">
        Create a task in <RouterLink to="/tasks" class="font-semibold text-accent-deep underline">Tasks</RouterLink> and it will show up here.
      </p>
    </div>

    <div v-else class="mt-4 space-y-4">
      <dl class="grid grid-cols-2 gap-4 min-[60rem]:grid-cols-5">
        <div v-for="stat in stats" :key="stat.label" class="rounded-card bg-paper-2 p-4">
          <dt class="text-sm text-ink-2">{{ stat.label }}</dt>
          <dd class="mt-1 text-3xl font-semibold tracking-tight tabular-nums" :class="stat.label === 'Overdue' && stat.value ? 'text-error' : 'text-ink'">
            {{ stat.value }}
          </dd>
        </div>
      </dl>

      <div class="grid gap-4 min-[60rem]:grid-cols-2">
        <div class="rounded-card bg-paper-2 p-4">
          <h2 class="text-sm font-semibold text-ink">Reminders</h2>
          <p v-if="!hasReminders" class="mt-3 text-sm text-muted">No deadlines in the next {{ WINDOW_DAYS }} days.</p>
          <template v-else>
            <div v-for="group in reminders.filter((g) => g.tasks.length)" :key="group.label" class="mt-3">
              <h3 class="text-xs font-semibold uppercase tracking-wide" :class="group.tone">{{ group.label }}</h3>
              <ul class="mt-1">
                <li v-for="task in group.tasks" :key="task.id" class="flex items-baseline justify-between gap-3 border-b border-rule py-2 text-sm last:border-0">
                  <span class="min-w-0 truncate text-ink">{{ task.title }}</span>
                  <span class="shrink-0 text-muted">{{ formatDay(dayOf(task)) }}</span>
                </li>
              </ul>
            </div>
          </template>
        </div>

        <div class="rounded-card bg-paper-2 p-4">
          <h2 class="text-sm font-semibold text-ink">Upcoming deadlines</h2>
          <p v-if="!nextDeadlines.length" class="mt-3 text-sm text-muted">Nothing due soon.</p>
          <ul v-else class="mt-3">
            <li v-for="task in nextDeadlines" :key="task.id" class="flex items-baseline justify-between gap-3 border-b border-rule py-2 text-sm last:border-0">
              <span class="min-w-0 truncate text-ink">{{ task.title }}</span>
              <span class="shrink-0 text-muted">{{ formatDay(dayOf(task)) }}</span>
            </li>
          </ul>
          <RouterLink to="/tasks" class="mt-3 inline-block text-sm font-semibold text-accent-deep underline">Open Tasks</RouterLink>
        </div>
      </div>
    </div>

    <div class="mt-4 rounded-card bg-paper-2 p-4">
      <h2 class="text-sm font-semibold text-ink">Assistant</h2>
      <div v-if="agentLoading && !agentStats" class="mt-3 h-12 animate-pulse rounded-card bg-paper-3" aria-label="Loading assistant stats" />
      <div v-else-if="agentError" class="mt-3 text-sm">
        <p role="alert" class="text-error">{{ agentError }}</p>
        <button type="button" class="mt-2 font-semibold text-accent-deep underline" @click="loadAgentStats">Try again</button>
      </div>
      <p v-else-if="!agentStats?.runs" class="mt-3 text-sm text-muted">
        No assistant requests yet. Ask something in <RouterLink to="/assistant" class="font-semibold text-accent-deep underline">Assistant</RouterLink>.
      </p>
      <dl v-else class="mt-3 grid grid-cols-3 gap-4">
        <div v-for="card in agentCards" :key="card.label">
          <dt class="text-sm text-ink-2">{{ card.label }}</dt>
          <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums" :class="card.label === 'Failed' && agentStats.errors ? 'text-error' : 'text-ink'">
            {{ card.value }}
          </dd>
        </div>
      </dl>
    </div>
  </section>
</template>
