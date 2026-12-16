<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ScanSearch } from '@lucide/vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Paginator from 'primevue/paginator'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import CaseStatusTag from '../components/CaseStatusTag.vue'
import { getErrorMessage } from '../services/errors'
import { CASE_PAGE_SIZE, useCasesStore } from '../stores/cases'
import { useToastStore } from '../stores/toast'
import { CASE_STATUSES, CASE_TYPES } from '../types/case'

const store = useCasesStore()
const toast = useToastStore()
const route = useRoute()

function fromQuery(key: string, allowed: string[]) {
  const value = route.query[key]
  return typeof value === 'string' && allowed.includes(value) ? value : ''
}

store.filters = { q: '', caseType: fromQuery('type', CASE_TYPES), status: fromQuery('status', CASE_STATUSES) }

const typeOptions = [{ value: '', label: 'All types' }, ...CASE_TYPES.map((value) => ({ value, label: value }))]
const statusOptions = [{ value: '', label: 'All statuses' }, ...CASE_STATUSES.map((value) => ({ value, label: value }))]
const pages = computed(() => Math.max(1, Math.ceil(store.total / CASE_PAGE_SIZE)))

let timer: ReturnType<typeof setTimeout> | undefined
watch(
  () => store.filters,
  () => {
    clearTimeout(timer)
    timer = setTimeout(() => store.load(1), 300)
  },
  { deep: true },
)

async function scan() {
  try {
    const result = await store.scan()
    await store.loadStats()
    if (result.stopped_by_limit) {
      toast.push('The AI request limit was reached. Run the scan again in a minute.', 'error')
    } else if (result.remaining) {
      toast.push(`${result.cases_created} new cases. ${result.remaining} emails are still waiting, scan again to continue.`)
    } else {
      toast.push(result.cases_created ? `${result.cases_created} new cases found.` : 'No new cases found.')
    }
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not scan your emails.'), 'error')
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString('en-GB')
}

onMounted(() => store.load(1))
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <section>
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight text-ink">Cases</h1>
        <p class="mt-1 text-sm text-ink-2">Warranty, return and repair requests found in your email.</p>
      </div>
      <Button label="Scan new emails" :loading="store.scanning" @click="scan">
        <template #icon><ScanSearch class="size-4" aria-hidden="true" /></template>
      </Button>
    </div>

    <form class="mt-4 flex flex-wrap items-center gap-3" role="search" @submit.prevent="store.load(1)">
      <InputText
        v-model="store.filters.q"
        type="search"
        placeholder="Case number, customer or product"
        aria-label="Search cases"
        class="min-w-72 max-w-2xl flex-1"
      />
      <Select v-model="store.filters.caseType" :options="typeOptions" option-label="label" option-value="value" aria-label="Case type" placeholder="All types" class="w-44" />
      <Select v-model="store.filters.status" :options="statusOptions" option-label="label" option-value="value" aria-label="Status" placeholder="All statuses" class="w-48" />
      <Button v-if="store.hasFilters" label="Clear" severity="secondary" variant="text" @click="store.resetFilters()" />
    </form>

    <div v-if="store.loading && !store.items.length" class="mt-4 space-y-3" aria-label="Loading cases">
      <Skeleton v-for="n in 6" :key="n" height="2.5rem" borderRadius="16px" />
    </div>

    <div v-else-if="store.error && !store.items.length" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load cases</h2>
      <Message severity="error" size="small" variant="simple" class="mt-1">{{ store.error }}</Message>
      <Button class="mt-4" label="Try again" :loading="store.loading" @click="store.load(store.page)" />
    </div>

    <div v-else-if="!store.items.length" class="py-12 text-center">
      <h2 class="text-lg font-semibold text-ink">{{ store.hasFilters ? 'No cases match' : 'No cases yet' }}</h2>
      <p class="mt-1 text-sm text-ink-2">
        {{ store.hasFilters ? 'Try other filters.' : 'Sync your inbox, then scan new emails to find warranty and return requests.' }}
      </p>
    </div>

    <div v-else class="mt-4">
      <DataTable :value="store.items" data-key="id" aria-label="Cases">
        <Column header="Case">
          <template #body="{ data }">
            <RouterLink :to="`/cases/${data.id}`" class="font-semibold text-accent hover:underline">#{{ data.number }}</RouterLink>
          </template>
        </Column>
        <Column header="Customer">
          <template #body="{ data }">{{ data.customer_name || data.customer_email || 'Unknown' }}</template>
        </Column>
        <Column header="Product">
          <template #body="{ data }">
            {{ [data.product_name, data.product_model].filter(Boolean).join(' ') || 'Not specified' }}
          </template>
        </Column>
        <Column field="case_type" header="Type" />
        <Column header="Status">
          <template #body="{ data }"><CaseStatusTag :value="data.status" kind="status" /></template>
        </Column>
        <Column header="Warranty">
          <template #body="{ data }"><CaseStatusTag :value="data.warranty_status" kind="warranty" /></template>
        </Column>
        <Column header="Updated">
          <template #body="{ data }">{{ formatDate(data.updated_at) }}</template>
        </Column>
      </DataTable>
      <Message v-if="store.error" severity="error" size="small" variant="simple" class="mt-3">{{ store.error }}</Message>
      <Paginator
        v-if="pages > 1"
        :rows="CASE_PAGE_SIZE"
        :total-records="store.total"
        :first="(store.page - 1) * CASE_PAGE_SIZE"
        template="PrevPageLink CurrentPageReport NextPageLink"
        current-page-report-template="Page {currentPage} of {totalPages}"
        @page="store.load($event.page + 1)"
      />
    </div>
  </section>
</template>
