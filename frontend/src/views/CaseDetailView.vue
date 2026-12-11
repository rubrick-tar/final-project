<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ArrowLeft } from '@lucide/vue'
import Button from 'primevue/button'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import CaseReply from '../components/CaseReply.vue'
import CaseStatusTag from '../components/CaseStatusTag.vue'
import { getErrorMessage } from '../services/errors'
import { useCasesStore } from '../stores/cases'
import { useToastStore } from '../stores/toast'
import { CASE_STATUSES } from '../types/case'

const route = useRoute()
const store = useCasesStore()
const toast = useToastStore()

const id = computed(() => String(route.params.id))
const statusOptions = CASE_STATUSES.map((value) => ({ value, label: value }))
const lastEmail = computed(() => store.detail?.emails.at(-1) ?? null)

const MISSING_LABELS: Record<string, string> = {
  serial_number: 'Serial number',
  purchase_date: 'Purchase date',
  proof_of_purchase: 'Proof of purchase',
  product_model: 'Product model',
  issue_description: 'Description of the problem',
}

const facts = computed(() => {
  const c = store.detail
  if (!c) return []
  return [
    ['Customer', [c.customer_name, c.customer_email].filter(Boolean).join(' · ')],
    ['Product', [c.product_name, c.product_model].filter(Boolean).join(' ')],
    ['Serial number', c.serial_number ?? ''],
    ['Purchase date', c.purchase_date ? new Date(c.purchase_date).toLocaleDateString('en-GB') : ''],
    ['Proof of purchase', c.proof_of_purchase ? 'Provided' : 'Not provided'],
    ['Customer wants', c.desired_resolution ?? ''],
  ] as [string, string][]
})

async function changeStatus(status: string) {
  try {
    await store.setStatus(id.value, status)
    toast.push('Status updated.')
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not update the status.'), 'error')
  }
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })
}

onMounted(() => store.loadDetail(id.value))
watch(id, (value) => store.loadDetail(value))
</script>

<template>
  <section>
    <RouterLink to="/cases" class="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
      <ArrowLeft class="size-4" aria-hidden="true" /> All cases
    </RouterLink>

    <div v-if="store.detailLoading" class="mt-4 space-y-3" aria-label="Loading case">
      <Skeleton width="40%" height="2rem" />
      <Skeleton height="8rem" borderRadius="16px" />
      <Skeleton height="8rem" borderRadius="16px" />
    </div>

    <div v-else-if="store.detailError" class="mt-4 rounded-card bg-paper-2 p-6">
      <h1 class="text-base font-semibold text-ink">Could not load this case</h1>
      <Message severity="error" size="small" variant="simple" class="mt-1">{{ store.detailError }}</Message>
      <Button class="mt-4" label="Try again" @click="store.loadDetail(id)" />
    </div>

    <div v-else-if="store.detail" class="mt-4 space-y-6">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight text-ink">Case #{{ store.detail.number }}</h1>
          <p class="mt-1 text-sm text-ink-2">{{ store.detail.case_type }}</p>
        </div>
        <div class="flex items-center gap-2">
          <label for="case-status" class="text-sm text-ink-2">Status</label>
          <Select
            :model-value="store.detail.status"
            input-id="case-status"
            :options="statusOptions"
            option-label="label"
            option-value="value"
            @update:model-value="changeStatus"
          />
        </div>
      </div>

      <div class="grid gap-4 min-[60rem]:grid-cols-2">
        <div class="rounded-card bg-paper-2 p-4">
          <h2 class="text-base font-semibold text-ink">Case details</h2>
          <dl class="mt-3 space-y-2 text-sm">
            <div v-for="[label, value] in facts" :key="label" class="flex gap-3">
              <dt class="w-32 shrink-0 text-muted">{{ label }}</dt>
              <dd class="min-w-0 text-ink [overflow-wrap:anywhere]">{{ value || 'Not provided' }}</dd>
            </div>
            <div class="flex gap-3">
              <dt class="w-32 shrink-0 text-muted">Problem</dt>
              <dd class="min-w-0 whitespace-pre-line text-ink [overflow-wrap:anywhere]">{{ store.detail.issue_description || 'Not provided' }}</dd>
            </div>
          </dl>
        </div>

        <div class="rounded-card bg-paper-2 p-4">
          <div class="flex items-center justify-between gap-2">
            <h2 class="text-base font-semibold text-ink">Warranty check</h2>
            <CaseStatusTag :value="store.detail.warranty_status" kind="warranty" />
          </div>
          <p class="mt-1 text-xs text-muted">An automatic preliminary check. The decision is yours.</p>
          <ul v-if="store.detail.warranty_reasons.length" class="mt-3 list-disc space-y-1 pl-5 text-sm text-ink">
            <li v-for="reason in store.detail.warranty_reasons" :key="reason">{{ reason }}</li>
          </ul>
          <p v-else class="mt-3 text-sm text-ink-2">No notes yet.</p>
          <h3 class="mt-4 text-sm font-semibold text-ink">Missing information</h3>
          <ul v-if="store.detail.missing_info.length" class="mt-1 list-disc space-y-1 pl-5 text-sm text-ink">
            <li v-for="item in store.detail.missing_info" :key="item">{{ MISSING_LABELS[item] ?? item }}</li>
          </ul>
          <p v-else class="mt-1 text-sm text-ink-2">Nothing is missing.</p>
        </div>
      </div>

      <div class="rounded-card bg-paper-2 p-4">
        <h2 class="text-base font-semibold text-ink">Correspondence</h2>
        <ul v-if="store.detail.emails.length" class="mt-3 divide-y divide-rule">
          <li v-for="email in store.detail.emails" :key="email.id" class="py-3">
            <div class="flex flex-wrap items-baseline justify-between gap-2">
              <p class="min-w-0 font-medium text-ink [overflow-wrap:anywhere]">{{ email.subject || '(no subject)' }}</p>
              <p class="text-xs text-muted">{{ formatDateTime(email.received_at) }}</p>
            </div>
            <p class="text-sm text-ink-2 [overflow-wrap:anywhere]">{{ email.sender }}</p>
            <p v-if="email.snippet" class="mt-1 text-sm text-ink-2 [overflow-wrap:anywhere]">{{ email.snippet }}</p>
          </li>
        </ul>
        <p v-else class="mt-3 text-sm text-ink-2">No emails are linked to this case.</p>
      </div>

      <CaseReply
        v-if="lastEmail"
        :key="lastEmail.id"
        :email-id="lastEmail.id"
        :subject="lastEmail.subject"
        @sent="store.loadDetail(id)"
      />
    </div>
  </section>
</template>
