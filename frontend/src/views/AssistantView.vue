<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { LoaderCircle, Plus, Send, Trash2, Wrench } from '@lucide/vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import Textarea from 'primevue/textarea'
import { getErrorMessage } from '../services/errors'
import { plainText } from '../services/text'
import { useAssistantStore } from '../stores/assistant'
import { useToastStore } from '../stores/toast'
import type { Approval, Conversation } from '../types/assistant'

const store = useAssistantStore()
const toast = useToastStore()
const draft = ref('')
const thread = ref<HTMLElement | null>(null)
const resolving = ref('')
const deleteVisible = ref(false)
const deleteTarget = ref<Conversation | null>(null)

const toolLabels: Record<string, string> = {
  search_emails: 'Searched emails',
  get_email_details: 'Opened an email',
  summarize_email: 'Summarized an email',
  generate_reply: 'Wrote a reply',
  save_email_draft: 'Proposed a draft',
  search_cases: 'Searched cases',
  get_case: 'Opened a case',
  update_case_status: 'Proposed a status change',
  check_warranty_for: 'Checked a warranty',
  get_attention_list: 'Checked what needs attention',
  draft_info_requests: 'Prepared replies asking for missing information',
  scan_new_emails: 'Scanned new emails',
  close_stale_cases: 'Looked for cases to close',
  find_rule_gaps: 'Looked for products without a warranty rule',
  propose_warranty_rules: 'Proposed warranty rules',
  forecast_warranty_expiry: 'Forecast warranty expiry',
  search_legal_texts: 'Searched the consumer protection law',
}


interface BatchDraft {
  number: number
  customer: string
  missing: string[]
  body: string
}

function draftsOf(approval: Approval): BatchDraft[] {
  const drafts = approval.arguments.drafts
  return Array.isArray(drafts) ? (drafts as BatchDraft[]) : []
}

interface StaleCase {
  number: number
  customer: string | null
  days_waiting: number
}

function staleCasesOf(approval: Approval): StaleCase[] {
  const cases = approval.arguments.cases
  return Array.isArray(cases) ? (cases as StaleCase[]) : []
}

interface NewRule {
  product: string
  months: number
}

function rulesOf(approval: Approval): NewRule[] {
  const rules = approval.arguments.rules
  return Array.isArray(rules) ? (rules as NewRule[]) : []
}

function approvalTitle(approval: Approval) {
  if (approval.tool_name === 'save_email_draft') return 'Save this reply as a Gmail draft?'
  if (approval.tool_name === 'update_case_status') return 'Change the status of this case?'
  if (approval.tool_name === 'save_email_drafts') return `Save ${draftsOf(approval).length} replies as Gmail drafts?`
  if (approval.tool_name === 'close_cases') return `Close ${staleCasesOf(approval).length} cases?`
  if (approval.tool_name === 'add_warranty_rules') return `Add ${rulesOf(approval).length} warranty rules?`
  return `Allow ${approval.tool_name}?`
}

async function send() {
  if (await store.send(draft.value)) draft.value = ''
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    send()
  }
}

async function resolve(approval: Approval, action: 'approve' | 'reject') {
  resolving.value = approval.id
  try {
    await store.resolve(approval.id, action)
    toast.push(action === 'approve' ? 'Done.' : 'Rejected.')
  } catch (e) {
    const status = (e as { response?: { status?: number } }).response?.status
    toast.push(status === 409 ? 'This action was already handled.' : getErrorMessage(e, 'Could not complete the action.'), 'error')
  } finally {
    resolving.value = ''
  }
}

function askDelete(conversation: Conversation) {
  deleteTarget.value = conversation
  deleteVisible.value = true
}

async function confirmDelete() {
  const conversation = deleteTarget.value
  deleteVisible.value = false
  if (!conversation) return
  try {
    await store.remove(conversation.id)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not delete the conversation.'), 'error')
  }
}

watch(
  () => [store.items.length, store.items[store.items.length - 1]],
  async () => {
    await nextTick()
    thread.value?.scrollTo({ top: thread.value.scrollHeight })
  },
  { deep: true },
)

onMounted(() => store.loadConversations())
</script>

<template>
  <section class="grid gap-4 min-[60rem]:h-[calc(100dvh-7.5rem)] min-[60rem]:grid-cols-[16rem_1fr] min-[60rem]:grid-rows-[minmax(0,1fr)]">
    <aside class="min-w-0 min-[60rem]:overflow-y-auto">
      <div class="flex items-center justify-between gap-2">
        <h1 class="text-2xl font-semibold tracking-tight text-ink">Assistant</h1>
        <button
          type="button"
          class="inline-flex cursor-pointer items-center gap-1 text-sm font-semibold text-accent-deep hover:underline disabled:cursor-not-allowed disabled:opacity-50"
          :disabled="store.sending"
          @click="store.newChat()"
        >
          <Plus class="size-3.5" aria-hidden="true" />New
        </button>
      </div>

      <div v-if="store.conversationsLoading && !store.conversations.length" class="mt-4 space-y-3" aria-label="Loading conversations">
        <Skeleton v-for="n in 4" :key="n" height="1rem" />
      </div>
      <div v-else-if="store.conversationsError && !store.conversations.length" class="mt-4 text-sm">
        <Message severity="error" size="small" variant="simple">{{ store.conversationsError }}</Message>
        <Button class="mt-2" label="Try again" severity="secondary" variant="text" @click="store.loadConversations()" />
      </div>
      <p v-else-if="!store.conversations.length" class="mt-4 text-sm text-muted">No conversations yet.</p>
      <ul v-else class="mt-4" aria-label="Conversations">
        <li
          v-for="conversation in store.conversations"
          :key="conversation.id"
          class="mb-2 flex items-center gap-1 rounded-full bg-paper py-0.5 pl-1 pr-1 shadow-[0_1px_3px_oklch(35%_0.1_290/0.28)] ring-1 ring-rule"
        >
          <Button
            :label="conversation.title || 'Untitled'"
            :severity="conversation.id === store.activeId ? undefined : 'secondary'"
            :variant="conversation.id === store.activeId ? 'outlined' : 'text'"
            class="min-w-0 flex-1 justify-start"
            :disabled="store.sending"
            @click="store.open(conversation.id)"
          />
          <Button
            severity="secondary"
            variant="text"
            rounded
            :aria-label="`Delete conversation ${conversation.title || 'Untitled'}`"
            :disabled="store.sending"
            @click="askDelete(conversation)"
          >
            <template #icon><Trash2 class="size-4" aria-hidden="true" /></template>
          </Button>
        </li>
      </ul>
    </aside>

    <div class="flex min-h-[70vh] min-w-0 min-[60rem]:min-h-0 flex-col rounded-card bg-paper-2 p-4">
      <div ref="thread" class="flex-1 space-y-3 overflow-y-auto" aria-live="polite" :aria-busy="store.sending">
        <div v-if="store.messagesLoading" class="space-y-3" aria-label="Loading messages">
          <Skeleton class="ml-auto" width="50%" height="2.5rem" borderRadius="16px" />
          <Skeleton width="75%" height="4rem" borderRadius="16px" />
        </div>
        <div v-else-if="store.messagesError" class="p-4">
          <Message severity="error" size="small" variant="simple">{{ store.messagesError }}</Message>
          <Button class="mt-3" label="Try again" @click="store.activeId && store.open(store.activeId)" />
        </div>
        <div v-else-if="!store.items.length" class="py-12 text-center">
          <h2 class="text-lg font-semibold text-ink">Ask about your mail and cases</h2>
          <p class="mt-1 text-sm text-ink-2">For example: “Which cases are waiting for information?”</p>
        </div>
        <template v-else>
        <template v-for="(item, index) in store.items" :key="index">
          <p v-if="item.kind === 'user'" class="ml-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-2xl bg-accent px-4 py-2 text-sm text-accent-ink [overflow-wrap:anywhere]">
            {{ item.text }}
          </p>
          <p v-else-if="item.kind === 'assistant'" class="w-fit max-w-[85%] whitespace-pre-wrap rounded-2xl bg-paper px-4 py-2 text-sm text-ink [overflow-wrap:anywhere]">
            {{ plainText(item.text) }}<LoaderCircle v-if="!item.text && store.sending" class="size-4 animate-spin" role="img" aria-label="Thinking" />
          </p>
          <p v-else class="flex w-fit max-w-[85%] items-center gap-2 rounded-2xl bg-paper-3 px-4 py-2 text-sm text-ink-2">
            <Wrench class="size-4 shrink-0" aria-hidden="true" />
            {{ toolLabels[item.name] ?? item.name }}
            <LoaderCircle v-if="item.result === null && store.sending" class="size-4 animate-spin" role="img" aria-label="Running" />
          </p>
        </template>
        </template>
        <p v-if="store.sending && store.items[store.items.length - 1]?.kind !== 'assistant'" class="flex items-center gap-2 text-sm text-muted">
          <LoaderCircle class="size-4 animate-spin" aria-hidden="true" />
          Thinking…
        </p>
      </div>

      <div v-for="approval in store.approvals" :key="approval.id" class="mt-3 rounded-2xl bg-paper p-4">
        <h3 class="font-semibold text-ink">{{ approvalTitle(approval) }}</h3>
        <p v-if="approval.tool_name === 'save_email_draft'" class="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded-2xl bg-paper-2 p-3 text-sm [overflow-wrap:anywhere]">{{ approval.arguments.body }}</p>
        <p v-else-if="approval.tool_name === 'update_case_status'" class="mt-2 text-sm text-ink-2">
          Case #{{ approval.arguments.number }} will be set to {{ approval.arguments.status }}.
        </p>
        <ul v-else-if="approval.tool_name === 'save_email_drafts'" class="mt-2 max-h-80 space-y-3 overflow-auto">
          <li v-for="draft in draftsOf(approval)" :key="draft.number" class="rounded-2xl bg-paper-2 p-3 text-sm">
            <p class="font-medium text-ink">Case #{{ draft.number }} · {{ draft.customer }}</p>
            <p class="text-ink-2">Asks for: {{ draft.missing.join(', ') }}</p>
            <p class="mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]">{{ draft.body }}</p>
          </li>
        </ul>
        <ul v-else-if="approval.tool_name === 'close_cases'" class="mt-2 max-h-80 space-y-2 overflow-auto">
          <li v-for="item in staleCasesOf(approval)" :key="item.number" class="rounded-2xl bg-paper-2 p-3 text-sm">
            <p class="font-medium text-ink">Case #{{ item.number }} · {{ item.customer || 'Unknown customer' }}</p>
            <p class="text-ink-2">No answer for {{ item.days_waiting }} {{ item.days_waiting === 1 ? 'day' : 'days' }}</p>
          </li>
        </ul>
        <ul v-else-if="approval.tool_name === 'add_warranty_rules'" class="mt-2 max-h-80 space-y-2 overflow-auto">
          <li v-for="rule in rulesOf(approval)" :key="rule.product" class="rounded-2xl bg-paper-2 p-3 text-sm">
            <p class="font-medium text-ink [overflow-wrap:anywhere]">{{ rule.product }}</p>
            <p class="text-ink-2">{{ rule.months }} {{ rule.months === 1 ? 'month' : 'months' }}</p>
          </li>
        </ul>
        <div class="mt-3 flex justify-end gap-2">
          <Button label="Reject" severity="secondary" variant="outlined" :disabled="!!resolving" @click="resolve(approval, 'reject')" />
          <Button label="Approve" :loading="resolving === approval.id" :disabled="!!resolving" @click="resolve(approval, 'approve')" />
        </div>
      </div>

      <Message v-if="store.sendError" severity="error" size="small" variant="simple" class="mt-3">{{ store.sendError }}</Message>
      <form class="mt-3 flex items-center gap-2" @submit.prevent="send">
        <Textarea
          v-model="draft"
          rows="2"
          maxlength="4000"
          aria-label="Message"
          placeholder="Message the assistant…"
          auto-resize
          class="min-w-0 flex-1 resize-none"
          @keydown="onKeydown"
        />
        <Button type="submit" label="Send" :loading="store.sending" :disabled="!draft.trim()">
          <template #icon><Send class="size-4" aria-hidden="true" /></template>
        </Button>
      </form>
    </div>

    <Dialog v-model:visible="deleteVisible" modal header="Delete this conversation?" :style="{ width: '28rem' }" dismissable-mask>
      <p class="text-sm text-ink-2 [overflow-wrap:anywhere]">{{ deleteTarget?.title || 'Untitled' }}</p>
      <p class="mt-2 text-sm text-muted">Its messages and pending approvals will be removed.</p>
      <div class="mt-4 flex justify-end gap-2">
        <Button label="Cancel" severity="secondary" variant="outlined" @click="deleteVisible = false" />
        <Button label="Delete" @click="confirmDelete" />
      </div>
    </Dialog>
  </section>
</template>
