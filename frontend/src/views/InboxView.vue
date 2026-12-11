<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowLeft, LoaderCircle, Paperclip, RefreshCw } from '@lucide/vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import DatePicker from 'primevue/datepicker'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Paginator from 'primevue/paginator'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import { fromInputDay, localDay, toInputDay } from '../services/dates'
import { getErrorMessage } from '../services/errors'
import { PAGE_SIZE, useEmailsStore } from '../stores/emails'
import { useTasksStore } from '../stores/tasks'
import { useToastStore } from '../stores/toast'
import { CATEGORIES, PRIORITIES, type ReplyStyle } from '../types/email'
import type { TaskSuggestion } from '../types/task'

const store = useEmailsStore()
const toast = useToastStore()
const tasks = useTasksStore()
let timer: ReturnType<typeof setTimeout> | undefined

function dateFilter(key: 'from' | 'to') {
  return computed<Date | null>({
    get() {
      const day = fromInputDay(store.filters[key])
      return day ? new Date(`${day}T00:00:00`) : null
    },
    set(value) {
      store.filters[key] = value ? toInputDay(localDay(value)) : ''
    },
  })
}
const fromDate = dateFilter('from')
const toDate = dateFilter('to')

const categoryOptions = [
  { value: '', label: 'Any' },
  ...CATEGORIES.map((c) => ({ value: c, label: c })),
  { value: 'unclassified', label: 'Unclassified' },
]
const priorityOptions = [{ value: '', label: 'Any' }, ...PRIORITIES.map((p) => ({ value: p, label: p }))]
const toneOptions = [
  { value: 'formal', label: 'Formal' },
  { value: 'neutral', label: 'Neutral' },
  { value: 'friendly', label: 'Friendly' },
]

const selection = computed(() => store.items.find((email) => email.id === store.selectedId) ?? null)
const busy = ref<'' | 'summary' | 'spam' | 'classify' | 'reply' | 'draft' | 'send' | 'tasks'>('')
const replyOpen = ref(false)
const replyStyle = ref<ReplyStyle>('neutral')
const replyText = ref('')
const replySubjectText = ref('')
const confirmVisible = ref(false)
const classifyingAll = ref(false)

interface Suggestion extends TaskSuggestion {
  added: boolean
}
const suggestions = ref<Suggestion[] | null>(null)

async function run(action: Exclude<typeof busy.value, ''>, task: () => Promise<unknown>, success?: string) {
  busy.value = action
  try {
    await task()
    if (success) toast.push(success)
    return true
  } catch (e) {
    toast.push(getErrorMessage(e, 'The AI request failed. Try again later.'), 'error')
    return false
  } finally {
    busy.value = ''
  }
}

function summarize(id: string) {
  run('summary', () => store.summarize(id))
}

async function classifyAll() {
  classifyingAll.value = true
  try {
    const result = await store.classifyBatch()
    const left = result.remaining ? ` ${result.remaining} left.` : ''
    const failed = result.failed ? ` ${result.failed} could not be classified.` : ''
    if (result.stopped_by_limit) {
      toast.push(`The AI limit was reached after ${result.classified} emails.${left} Try again in a minute.`, 'error')
    } else {
      toast.push(`Classified ${result.classified} emails.${left}${failed}`)
    }
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not classify your mail.'), 'error')
  } finally {
    classifyingAll.value = false
  }
}

function toggleSpam(id: string, isSpam: boolean) {
  run('spam', () => store.setSpam(id, isSpam), isSpam ? 'Marked as spam.' : 'Moved out of spam.')
}

function classify(id: string) {
  run('classify', () => store.classify(id))
}

function generateReply(id: string) {
  replyOpen.value = true
  run('reply', async () => {
    replyText.value = await store.generateReply(id, replyStyle.value)
  })
}

function extractTasks(id: string) {
  run('tasks', async () => {
    suggestions.value = (await store.extractTasks(id)).map((item) => ({ ...item, added: false }))
  })
}

async function addTask(emailId: string, item: Suggestion) {
  const title = item.title.trim()
  if (!title) return
  try {
    await tasks.create({
      title,
      description: item.description,
      priority: item.priority,
      due_date: item.due_date,
      source_email_id: emailId,
    })
    item.added = true
    toast.push('Task added.')
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not add the task.'), 'error')
  }
}

function saveDraft(id: string) {
  run('draft', () => store.saveDraft(id, replyText.value, subjectToSend()), 'Draft saved to Gmail.')
}

async function confirmSend(id: string) {
  confirmVisible.value = false
  if (await run('send', () => store.sendReply(id, replyText.value, subjectToSend()), 'Reply sent.')) {
    replyOpen.value = false
    replyText.value = ''
  }
}

watch(
  () => store.selectedId,
  () => {
    replyOpen.value = false
    replyText.value = ''
    suggestions.value = null
  },
)

function replySubject(subject: string) {
  return subject.toLowerCase().startsWith('re:') ? subject : `Re: ${subject}`.trim()
}

function subjectToSend() {
  return replySubjectText.value.trim() || replySubject(store.selected?.subject ?? '')
}

function openReply(subject: string) {
  replySubjectText.value = replySubject(subject)
  replyOpen.value = true
}

function senderName(sender: string) {
  const match = sender.match(/^\s*"?([^"<]+?)"?\s*<.+>\s*$/)
  return match ? match[1] : sender
}

async function goTo(page: number) {
  if (page === store.page) return
  await store.load(page)
  window.scrollTo({ top: 0 })
}

function shortDate(iso: string) {
  const d = new Date(iso)
  const now = new Date()
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  const sameYear = d.getFullYear() === now.getFullYear()
  return d.toLocaleDateString('en-GB', sameYear ? { month: 'short', day: 'numeric' } : { dateStyle: 'medium' })
}

function fullDate(iso: string) {
  return new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

async function sync() {
  try {
    const created = await store.sync()
    toast.push(created ? `${created} new ${created === 1 ? 'email' : 'emails'} synced.` : 'Inbox is up to date.')
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not sync your mail.'), 'error')
  }
}

watch(
  () => store.filters,
  () => {
    clearTimeout(timer)
    timer = setTimeout(() => store.load(), 300)
  },
  { deep: true },
)

onMounted(() => store.load())
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <section>
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-semibold tracking-tight text-ink">Inbox</h1>
      <div class="flex flex-wrap gap-2">
        <Button
          label="Classify unclassified"
          severity="secondary"
          variant="outlined"
          :loading="classifyingAll"
          :disabled="store.syncing"
          @click="classifyAll"
        />
        <Button label="Sync Gmail" :loading="store.syncing" @click="sync">
          <template #icon><RefreshCw class="size-4" aria-hidden="true" /></template>
        </Button>
      </div>
    </div>

    <div class="mt-4 flex flex-wrap items-center gap-3">
      <InputText
        v-model="store.filters.q"
        type="search"
        placeholder="Search mail…"
        autocomplete="off"
        aria-label="Search mail"
        class="w-full max-w-md"
      />
      <div class="inline-flex items-center gap-2 text-sm text-ink-2">
        <Checkbox v-model="store.filters.unreadOnly" input-id="filter-unread" binary />
        <label for="filter-unread">Unread</label>
      </div>
      <div class="inline-flex items-center gap-2 text-sm text-ink-2">
        <Checkbox v-model="store.filters.attachmentsOnly" input-id="filter-attachments" binary />
        <label for="filter-attachments">Attachments</label>
      </div>
      <div class="inline-flex items-center gap-2 text-sm text-ink-2">
        <Checkbox v-model="store.filters.spamOnly" input-id="filter-spam" binary />
        <label for="filter-spam">Spam only</label>
      </div>
    </div>

    <div class="mt-3 flex flex-wrap items-end gap-3">
      <div class="flex flex-col gap-1">
        <label for="filter-sender" class="text-xs text-muted">Sender</label>
        <InputText id="filter-sender" v-model="store.filters.sender" type="search" autocomplete="off" placeholder="Name or address" class="w-48" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="filter-category" class="text-xs text-muted">Category</label>
        <Select v-model="store.filters.category" input-id="filter-category" :options="categoryOptions" option-label="label" option-value="value" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="filter-priority" class="text-xs text-muted">Priority</label>
        <Select v-model="store.filters.priority" input-id="filter-priority" :options="priorityOptions" option-label="label" option-value="value" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="filter-from" class="text-xs text-muted">From</label>
        <DatePicker v-model="fromDate" input-id="filter-from" date-format="dd.mm.yy" placeholder="DD.MM.YYYY" show-button-bar class="w-36" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="filter-to" class="text-xs text-muted">To</label>
        <DatePicker v-model="toDate" input-id="filter-to" date-format="dd.mm.yy" placeholder="DD.MM.YYYY" show-button-bar class="w-36" />
      </div>
      <Button v-if="store.hasFilters" label="Reset" severity="secondary" variant="outlined" @click="store.resetFilters()" />
    </div>

    <div class="mt-4 grid gap-6 min-[60rem]:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <div :class="{ 'max-[59.99rem]:hidden': store.selected }" class="min-w-0">
        <div v-if="store.loading && !store.items.length" class="space-y-4 py-4" aria-label="Loading mail">
          <div v-for="n in 5" :key="n" class="space-y-2 border-b border-rule pb-4">
            <Skeleton width="33%" height="0.875rem" />
            <Skeleton width="75%" height="0.875rem" />
            <Skeleton width="50%" height="0.875rem" />
          </div>
        </div>

        <div v-else-if="store.error && !store.items.length" class="rounded-card bg-paper-2 p-6">
          <h2 class="text-base font-semibold text-ink">Could not load your mail</h2>
          <Message severity="error" size="small" variant="simple" class="mt-1">{{ store.error }}</Message>
          <Button class="mt-4" label="Try again" :loading="store.loading" @click="store.load()" />
        </div>

        <div v-else-if="!store.items.length" class="py-12 text-center">
          <h2 class="text-lg font-semibold text-ink">No emails found</h2>
          <p class="mt-1 text-sm text-ink-2">
            Connect Gmail in Settings and sync, or change your search and filters.
          </p>
        </div>

        <div v-else>
          <DataTable
            :value="store.items"
            :selection="selection"
            selection-mode="single"
            data-key="id"
            aria-label="Messages"
            @row-select="store.select($event.data.id)"
          >
            <Column header="Message">
              <template #body="{ data: email }">
                <div class="grid gap-1">
                  <div class="flex items-center justify-between gap-3 text-sm text-muted">
                    <span class="min-w-0 truncate text-ink" :class="email.is_read ? 'font-medium' : 'font-bold'">
                      {{ senderName(email.sender) }}
                    </span>
                    <span class="flex shrink-0 items-center gap-2">
                      <Paperclip v-if="email.has_attachments" class="size-3.5" role="img" aria-label="Has attachments" />
                      {{ shortDate(email.received_at) }}
                    </span>
                  </div>
                  <div class="flex items-center gap-2">
                    <span class="min-w-0 truncate text-ink" :class="email.is_read ? '' : 'font-semibold'">
                      {{ email.subject || '(no subject)' }}
                    </span>
                    <Tag v-if="email.is_spam" value="Spam" severity="danger" rounded class="shrink-0" />
                    <Tag v-if="email.category" :value="email.category" :severity="email.priority === 'High' ? undefined : 'secondary'" rounded class="shrink-0" />
                  </div>
                  <div class="truncate text-sm text-ink-2">{{ email.summary ?? email.snippet }}</div>
                </div>
              </template>
            </Column>
          </DataTable>
          <Message v-if="store.error" severity="error" size="small" variant="simple" class="mt-3">{{ store.error }}</Message>
          <Paginator
            v-if="store.pages > 1"
            :rows="PAGE_SIZE"
            :total-records="store.total"
            :first="(store.page - 1) * PAGE_SIZE"
            template="PrevPageLink CurrentPageReport NextPageLink"
            current-page-report-template="Page {currentPage} of {totalPages}"
            @page="goTo($event.page + 1)"
          />
        </div>
      </div>

      <article v-if="store.selected" class="min-w-0 space-y-5" aria-label="Message details">
        <Button class="min-[60rem]:hidden" label="Back to inbox" severity="secondary" variant="text" @click="store.select(null)">
          <template #icon><ArrowLeft class="size-4" aria-hidden="true" /></template>
        </Button>
        <div>
          <h2 class="text-xl font-semibold tracking-tight text-ink [overflow-wrap:anywhere]">
            {{ store.selected.subject || '(no subject)' }}
          </h2>
          <p class="mt-1 text-sm text-muted">
            From {{ store.selected.sender }} · {{ fullDate(store.selected.received_at) }}
          </p>
          <div v-if="store.selected.category" class="mt-2 flex gap-2">
            <Tag :value="store.selected.category" severity="secondary" rounded />
            <Tag
              :value="`${store.selected.priority} priority`"
              :severity="store.selected.priority === 'High' ? undefined : 'secondary'"
              rounded
            />
          </div>
        </div>
        <div class="rounded-card bg-paper-2 p-4">
          <h3 class="text-base font-semibold text-ink">Preview</h3>
          <p class="mt-1 text-ink-2 [overflow-wrap:anywhere]">{{ store.selected.snippet || 'No preview available.' }}</p>
        </div>
        <div class="rounded-card bg-paper-2 p-4">
          <h3 class="text-base font-semibold text-ink">AI summary</h3>
          <p v-if="store.selected.summary" class="mt-1 text-ink-2 [overflow-wrap:anywhere]">{{ store.selected.summary }}</p>
          <p v-else class="mt-1 text-sm text-muted">No summary yet.</p>
        </div>
        <div class="flex flex-wrap gap-2">
          <Button
            v-if="!store.selected.summary"
            label="AI Summary"
            severity="secondary"
            variant="outlined"
            :loading="busy === 'summary'"
            :disabled="!!busy"
            @click="summarize(store.selected.id)"
          />
          <Button
            :label="store.selected.category ? 'Reclassify' : 'Classify'"
            severity="secondary"
            variant="outlined"
            :loading="busy === 'classify'"
            :disabled="!!busy"
            @click="classify(store.selected.id)"
          />
          <Button
            :label="store.selected.is_spam ? 'Not spam' : 'Mark as spam'"
            severity="secondary"
            variant="outlined"
            :loading="busy === 'spam'"
            :disabled="!!busy"
            @click="toggleSpam(store.selected.id, !store.selected.is_spam)"
          />
          <Button
            v-if="!store.selected.is_spam"
            label="Reply"
            severity="secondary"
            variant="outlined"
            :disabled="!!busy"
            @click="openReply(store.selected.subject)"
          />
          <Button
            v-if="!store.selected.is_spam"
            label="Create Task"
            severity="secondary"
            variant="outlined"
            :loading="busy === 'tasks'"
            :disabled="!!busy"
            @click="extractTasks(store.selected.id)"
          />
        </div>

        <div v-if="suggestions" class="rounded-card bg-paper-2 p-4">
          <h3 class="text-base font-semibold text-ink">Suggested tasks</h3>
          <p v-if="!suggestions.length" class="mt-1 text-sm text-muted">No tasks found in this email.</p>
          <ul v-else class="mt-2">
            <li v-for="(item, index) in suggestions" :key="index" class="flex flex-wrap items-center gap-2 border-b border-rule py-2 last:border-0">
              <InputText
                v-model="item.title"
                maxlength="255"
                autocomplete="off"
                :aria-label="`Task title ${index + 1}`"
                :disabled="item.added"
                class="min-w-0 flex-1"
              />
              <Tag :value="item.priority[0].toUpperCase() + item.priority.slice(1)" severity="secondary" rounded />
              <span v-if="item.due_date" class="text-xs text-muted">Due {{ item.due_date.slice(0, 10) }}</span>
              <Button
                :label="item.added ? 'Added' : 'Add'"
                severity="secondary"
                variant="outlined"
                :disabled="item.added || !item.title.trim()"
                @click="addTask(store.selected.id, item)"
              />
              <p v-if="item.description" class="basis-full whitespace-pre-line pl-4 text-sm text-ink-2 [overflow-wrap:anywhere]">{{ item.description }}</p>
            </li>
          </ul>
        </div>

        <p v-if="store.selected.is_spam" class="rounded-card bg-paper-2 p-4 text-sm text-ink-2">
          Gmail marked this message as spam. Replying and creating tasks are turned off, and the assistant does not see it. Use Not spam if it is a real message.
        </p>

        <form v-if="replyOpen && !store.selected.is_spam" class="space-y-3 rounded-card bg-paper-2 p-4" @submit.prevent>
          <div class="flex flex-wrap items-center justify-between gap-3">
            <h3 class="text-base font-semibold text-ink">Reply</h3>
            <div class="flex items-center gap-2">
              <label for="reply-style" class="text-sm text-ink-2">Tone</label>
              <Select v-model="replyStyle" input-id="reply-style" :options="toneOptions" option-label="label" option-value="value" />
              <Button
                :label="replyText ? 'Regenerate' : 'Generate'"
                severity="secondary"
                variant="outlined"
                :loading="busy === 'reply'"
                :disabled="!!busy"
                @click="generateReply(store.selected.id)"
              />
            </div>
          </div>
          <dl class="space-y-1 text-sm text-ink-2 [overflow-wrap:anywhere]">
            <div class="flex gap-2"><dt class="w-14 shrink-0 text-muted">To</dt><dd>{{ store.selected.sender }}</dd></div>
          </dl>
          <div class="flex items-center gap-2 text-sm">
            <label for="reply-subject" class="w-14 shrink-0 text-muted">Subject</label>
            <InputText
              id="reply-subject"
              v-model="replySubjectText"
              maxlength="255"
              autocomplete="off"
              :placeholder="replySubject(store.selected.subject)"
              class="min-w-0 flex-1"
            />
          </div>
          <Textarea
            v-model="replyText"
            rows="8"
            maxlength="4000"
            aria-label="Reply text"
            placeholder="Write your reply or generate one with AI…"
            fluid
          />
          <div class="flex flex-wrap justify-end gap-2">
            <Button label="Cancel" severity="secondary" variant="text" :disabled="!!busy" @click="replyOpen = false" />
            <Button
              label="Save draft"
              severity="secondary"
              variant="outlined"
              :loading="busy === 'draft'"
              :disabled="!!busy || !replyText.trim()"
              @click="saveDraft(store.selected.id)"
            />
            <Button label="Send" :loading="busy === 'send'" :disabled="!!busy || !replyText.trim()" @click="confirmVisible = true" />
          </div>
        </form>

        <Dialog v-model:visible="confirmVisible" modal header="Send this reply?" :style="{ width: '28rem' }" dismissable-mask>
          <p class="text-sm text-ink-2 [overflow-wrap:anywhere]">
            To {{ store.selected.sender }}. Subject: {{ subjectToSend() }}. Sent emails cannot be recalled.
          </p>
          <p class="mt-3 max-h-48 overflow-auto whitespace-pre-wrap rounded-2xl bg-paper-2 p-3 text-sm [overflow-wrap:anywhere]">{{ replyText }}</p>
          <div class="mt-4 flex justify-end gap-2">
            <Button label="Cancel" severity="secondary" variant="outlined" @click="confirmVisible = false" />
            <Button label="Send reply" @click="confirmSend(store.selected.id)" />
          </div>
        </Dialog>
      </article>
      <div
        v-else
        class="hidden rounded-card bg-paper-2 p-6 text-center text-sm text-ink-2 min-[60rem]:block"
      >
        Select an email to read it.
      </div>
    </div>
  </section>
</template>
