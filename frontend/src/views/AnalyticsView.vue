<script setup lang="ts">
import { computed, onMounted } from 'vue'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Message from 'primevue/message'
import ProgressBar from 'primevue/progressbar'
import Skeleton from 'primevue/skeleton'
import { useAnalyticsStore } from '../stores/analytics'
import { useCasesStore } from '../stores/cases'

const store = useAnalyticsStore()
const cases = useCasesStore()

function bars(values: Record<string, number> | undefined, labels: Record<string, string> = {}) {
  const items = Object.entries(values ?? {}).map(([key, value]) => ({
    label: labels[key] ?? key[0].toUpperCase() + key.slice(1),
    value,
  }))
  const max = Math.max(1, ...items.map((item) => item.value))
  return items.map((item) => ({ ...item, percent: (item.value / max) * 100 }))
}

const caseCards = computed(() => [
  { label: 'Cases', value: cases.stats?.total ?? 0 },
  { label: 'Needs attention', value: cases.stats?.needs_attention ?? 0, alert: true },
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

onMounted(() => {
  store.load()
  cases.loadStats()
})
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Analytics</h1>

    <div class="mt-6 grid gap-4 min-[60rem]:grid-cols-2">
      <Card>
        <template #title>Cases</template>
        <template #content>
        <Skeleton v-if="cases.statsLoading && !cases.stats" height="8rem" borderRadius="16px" aria-label="Loading case statistics" />
        <div v-else-if="cases.statsError && !cases.stats" class="text-sm">
          <Message severity="error" size="small" variant="simple">{{ cases.statsError }}</Message>
          <Button class="mt-2" label="Try again" severity="secondary" variant="text" @click="cases.loadStats" />
        </div>
        <p v-else-if="!cases.stats?.total" class="text-sm text-muted">No cases yet.</p>
        <template v-else>
          <dl class="grid grid-cols-2 gap-4">
            <div v-for="card in caseCards" :key="card.label">
              <dt class="text-sm text-ink-2">{{ card.label }}</dt>
              <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums text-ink">{{ card.value }}</dd>
            </div>
          </dl>
          <h3 class="mt-5 text-sm text-ink-2">By status</h3>
          <ul class="mt-2 space-y-2">
            <li v-for="item in bars(cases.stats.by_status)" :key="item.label" class="grid grid-cols-[10rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span class="text-ink-2">{{ item.label }}</span>
              <ProgressBar :value="item.percent" :show-value="false" />
              <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
            </li>
          </ul>
          <h3 class="mt-5 text-sm text-ink-2">By type</h3>
          <ul class="mt-2 space-y-2">
            <li v-for="item in bars(cases.stats.by_type)" :key="item.label" class="grid grid-cols-[10rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span class="text-ink-2">{{ item.label }}</span>
              <ProgressBar :value="item.percent" :show-value="false" />
              <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
            </li>
          </ul>
          <h3 class="mt-5 text-sm text-ink-2">By warranty check</h3>
          <ul class="mt-2 space-y-2">
            <li v-for="item in bars(cases.stats.by_warranty)" :key="item.label" class="grid grid-cols-[10rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span class="text-ink-2">{{ item.label }}</span>
              <ProgressBar :value="item.percent" :show-value="false" />
              <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
            </li>
          </ul>
        </template>
        </template>
      </Card>

      <Card>
        <template #title>Inbox</template>
        <template #content>
        <Skeleton v-if="store.loading && !store.emails" height="8rem" borderRadius="16px" aria-label="Loading inbox statistics" />
        <div v-else-if="store.errors.emails && !store.emails" class="text-sm">
          <Message severity="error" size="small" variant="simple">{{ store.errors.emails }}</Message>
          <Button class="mt-2" label="Try again" severity="secondary" variant="text" @click="store.load" />
        </div>
        <p v-else-if="!store.emails?.total && !store.emails?.spam" class="text-sm text-muted">No emails yet. Sync your inbox first.</p>
        <template v-else>
          <dl class="grid grid-cols-3 gap-4">
            <div v-for="card in emailCards" :key="card.label">
              <dt class="text-sm text-ink-2">{{ card.label }}</dt>
              <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums text-ink">{{ card.value }}</dd>
            </div>
          </dl>
          <h3 class="mt-5 text-sm text-ink-2">By category</h3>
          <ul class="mt-2 space-y-2">
            <li v-for="item in bars(store.emails?.by_category)" :key="item.label" class="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span class="text-ink-2">{{ item.label }}</span>
              <ProgressBar :value="item.percent" :show-value="false" />
              <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
            </li>
          </ul>
          <h3 class="mt-5 text-sm text-ink-2">By priority</h3>
          <ul class="mt-2 space-y-2">
            <li v-for="item in bars(store.emails?.by_priority)" :key="item.label" class="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span class="text-ink-2">{{ item.label }}</span>
              <ProgressBar :value="item.percent" :show-value="false" />
              <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
            </li>
          </ul>
        </template>
        </template>
      </Card>
    </div>

    <Card class="mt-4">
      <template #title>Assistant</template>
      <template #content>
      <Skeleton v-if="store.loading && !store.agent" height="3rem" borderRadius="16px" aria-label="Loading assistant statistics" />
      <div v-else-if="store.errors.agent && !store.agent" class="text-sm">
        <Message severity="error" size="small" variant="simple">{{ store.errors.agent }}</Message>
        <Button class="mt-2" label="Try again" severity="secondary" variant="text" @click="store.load" />
      </div>
      <p v-else-if="!store.agent?.runs" class="text-sm text-muted">No assistant requests yet.</p>
      <dl v-else class="mt-3 grid grid-cols-3 gap-4">
        <div v-for="card in agentCards" :key="card.label">
          <dt class="text-sm text-ink-2">{{ card.label }}</dt>
          <dd class="mt-1 text-2xl font-semibold tracking-tight tabular-nums" :class="card.label === 'Failed' && store.agent.errors ? 'text-error' : 'text-ink'">{{ card.value }}</dd>
        </div>
      </dl>
      </template>
    </Card>
  </section>
</template>
