<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowLeft, LoaderCircle, Paperclip, RefreshCw } from '@lucide/vue'
import PillButton from '../components/PillButton.vue'
import { fromInputDay } from '../services/dates'
import { getErrorMessage } from '../services/errors'
import { useEmailsStore } from '../stores/emails'
import { useTasksStore } from '../stores/tasks'
import { useToastStore } from '../stores/toast'
import { CATEGORIES, PRIORITIES, type ReplyStyle } from '../types/email'
import type { TaskSuggestion } from '../types/task'

const store = useEmailsStore()
const toast = useToastStore()
const tasks = useTasksStore()
let timer: ReturnType<typeof setTimeout> | undefined

const filterField =
  'h-9 rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted aria-[invalid=true]:outline-error'

function badDate(text: string) {
  return text.trim() !== '' && fromInputDay(text) === null
}

const outlineButton =
  'inline-flex h-9 items-center justify-center gap-2 rounded-full px-5 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink press hover:bg-paper-3 disabled:opacity-50'
const busy = ref<'' | 'summary' | 'spam' | 'classify' | 'reply' | 'draft' | 'send' | 'tasks'>('')
const replyOpen = ref(false)
const replyStyle = ref<ReplyStyle>('neutral')
const replyText = ref('')
const replySubjectText = ref('')
const confirmDialog = ref<HTMLDialogElement | null>(null)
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
  confirmDialog.value?.close()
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
        <button type="button" :class="outlineButton" :disabled="classifyingAll || store.syncing" @click="classifyAll">
          <LoaderCircle v-if="classifyingAll" class="size-4 animate-spin" aria-hidden="true" />
          Classify unclassified
        </button>
        <PillButton :loading="store.syncing" @click="sync">
          <RefreshCw v-if="!store.syncing" class="size-4" aria-hidden="true" />
          Sync Gmail
        </PillButton>
      </div>
    </div>

    <div class="mt-4 flex flex-wrap items-center gap-3">
      <input
        v-model="store.filters.q"
        type="search"
        placeholder="Search mail…"
        autocomplete="off"
        aria-label="Search mail"
        class="h-9 w-full max-w-md rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted"
      />
      <label class="inline-flex items-center gap-2 text-sm text-ink-2">
        <input v-model="store.filters.unreadOnly" type="checkbox" class="size-4 accent-accent" />
        Unread
      </label>
      <label class="inline-flex items-center gap-2 text-sm text-ink-2">
        <input v-model="store.filters.attachmentsOnly" type="checkbox" class="size-4 accent-accent" />
        Attachments
      </label>
      <label class="inline-flex items-center gap-2 text-sm text-ink-2">
        <input v-model="store.filters.spamOnly" type="checkbox" class="size-4 accent-accent" />
        Spam only
      </label>
    </div>

    <div class="mt-3 flex flex-wrap items-end gap-3">
      <div>
        <label for="filter-sender" class="block text-xs text-muted">Sender</label>
        <input id="filter-sender" v-model="store.filters.sender" type="search" autocomplete="off" placeholder="Name or address" :class="filterField" class="w-48" />
      </div>
      <div>
        <label for="filter-category" class="block text-xs text-muted">Category</label>
        <select id="filter-category" v-model="store.filters.category" :class="filterField">
          <option value="">Any</option>
          <option v-for="c in CATEGORIES" :key="c" :value="c">{{ c }}</option>
          <option value="unclassified">Unclassified</option>
        </select>
      </div>
      <div>
        <label for="filter-priority" class="block text-xs text-muted">Priority</label>
        <select id="filter-priority" v-model="store.filters.priority" :class="filterField">
          <option value="">Any</option>
          <option v-for="p in PRIORITIES" :key="p" :value="p">{{ p }}</option>
        </select>
      </div>
      <div>
        <label for="filter-from" class="block text-xs text-muted">From</label>
        <input id="filter-from" v-model="store.filters.from" inputmode="numeric" autocomplete="off" placeholder="DD.MM.YYYY" :aria-invalid="badDate(store.filters.from)" :class="filterField" class="w-32" />
      </div>
      <div>
        <label for="filter-to" class="block text-xs text-muted">To</label>
        <input id="filter-to" v-model="store.filters.to" inputmode="numeric" autocomplete="off" placeholder="DD.MM.YYYY" :aria-invalid="badDate(store.filters.to)" :class="filterField" class="w-32" />
      </div>
      <button v-if="store.hasFilters" type="button" :class="outlineButton" @click="store.resetFilters()">Reset</button>
    </div>
    <p v-if="badDate(store.filters.from) || badDate(store.filters.to)" role="alert" class="mt-2 text-sm text-error">
      Write dates as DD.MM.YYYY. An invalid date is ignored.
    </p>

    <div class="mt-4 grid gap-6 min-[60rem]:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <div :class="{ 'max-[59.99rem]:hidden': store.selected }" class="min-w-0">
        <div v-if="store.loading && !store.items.length" class="animate-pulse space-y-4 py-4" aria-label="Loading mail">
          <div v-for="n in 5" :key="n" class="space-y-2 border-b border-rule pb-4">
            <div class="h-3.5 w-1/3 rounded-full bg-paper-3" />
            <div class="h-3.5 w-3/4 rounded-full bg-paper-3" />
            <div class="h-3.5 w-1/2 rounded-full bg-paper-3" />
          </div>
        </div>

        <div v-else-if="store.error && !store.items.length" class="rounded-card bg-paper-2 p-6">
          <h2 class="text-base font-semibold text-ink">Could not load your mail</h2>
          <p role="alert" class="mt-1 text-sm text-error">{{ store.error }}</p>
          <PillButton class="mt-4" :loading="store.loading" @click="store.load()">Try again</PillButton>
        </div>

        <div v-else-if="!store.items.length" class="py-12 text-center">
          <h2 class="text-lg font-semibold text-ink">No emails found</h2>
          <p class="mt-1 text-sm text-ink-2">
            Connect Gmail in Settings and sync, or change your search and filters.
          </p>
        </div>

        <div v-else>
          <ul role="listbox" aria-label="Messages">
            <li
              v-for="email in store.items"
              :key="email.id"
              role="option"
              tabindex="0"
              :aria-selected="store.selectedId === email.id"
              class="grid cursor-pointer gap-1 border-b border-rule px-3 py-3 hover:bg-paper-2 aria-selected:bg-accent-soft"
              @click="store.select(email.id)"
              @keydown.enter.prevent="store.select(email.id)"
              @keydown.space.prevent="store.select(email.id)"
            >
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
                <span v-if="email.is_spam" class="shrink-0 rounded-full bg-paper-3 px-2 text-xs font-semibold text-error">Spam</span>
                <span
                  v-if="email.category"
                  class="shrink-0 rounded-full px-2 text-xs font-semibold"
                  :class="email.priority === 'High' ? 'bg-accent-soft text-accent-deep' : 'bg-paper-3 text-ink-2'"
                >
                  {{ email.category }}
                </span>
              </div>
              <div class="truncate text-sm text-ink-2">{{ email.summary ?? email.snippet }}</div>
            </li>
          </ul>
          <p v-if="store.error" role="alert" class="mt-3 text-sm text-error">{{ store.error }}</p>
          <nav v-if="store.pages > 1" class="mt-4 flex items-center justify-between gap-3" aria-label="Pages">
            <PillButton :disabled="store.loading || store.page <= 1" @click="goTo(store.page - 1)">Previous</PillButton>
            <span class="text-sm text-ink-2 tabular-nums">Page {{ store.page }} of {{ store.pages }}</span>
            <PillButton :disabled="store.loading || store.page >= store.pages" @click="goTo(store.page + 1)">Next</PillButton>
          </nav>
        </div>
      </div>

      <article
        v-if="store.selected"
        class="min-w-0 space-y-5"
        aria-label="Message details"
      >
        <button
          type="button"
          class="inline-flex h-9 items-center gap-2 rounded-full px-3 text-sm font-medium text-muted hover:bg-paper-3 hover:text-ink min-[60rem]:hidden"
          @click="store.select(null)"
        >
          <ArrowLeft class="size-4" aria-hidden="true" />
          Back to inbox
        </button>
        <div>
          <h2 class="text-xl font-semibold tracking-tight text-ink [overflow-wrap:anywhere]">
            {{ store.selected.subject || '(no subject)' }}
          </h2>
          <p class="mt-1 text-sm text-muted">
            From {{ store.selected.sender }} · {{ fullDate(store.selected.received_at) }}
          </p>
          <div v-if="store.selected.category" class="mt-2 flex gap-2">
            <span class="rounded-full bg-paper-3 px-3 py-0.5 text-xs font-semibold text-ink-2">{{ store.selected.category }}</span>
            <span
              class="rounded-full px-3 py-0.5 text-xs font-semibold"
              :class="store.selected.priority === 'High' ? 'bg-accent-soft text-accent-deep' : 'bg-paper-3 text-ink-2'"
            >
              {{ store.selected.priority }} priority
            </span>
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
          <button
            v-if="!store.selected.summary"
            type="button"
            :class="outlineButton"
            :disabled="!!busy"
            @click="summarize(store.selected.id)"
          >
            <LoaderCircle v-if="busy === 'summary'" class="size-4 animate-spin" aria-hidden="true" />
            AI Summary
          </button>
          <button type="button" :class="outlineButton" :disabled="!!busy" @click="classify(store.selected.id)">
            <LoaderCircle v-if="busy === 'classify'" class="size-4 animate-spin" aria-hidden="true" />
            {{ store.selected.category ? 'Reclassify' : 'Classify' }}
          </button>
          <button type="button" :class="outlineButton" :disabled="!!busy" @click="toggleSpam(store.selected.id, !store.selected.is_spam)">
            <LoaderCircle v-if="busy === 'spam'" class="size-4 animate-spin" aria-hidden="true" />
            {{ store.selected.is_spam ? 'Not spam' : 'Mark as spam' }}
          </button>
          <button v-if="!store.selected.is_spam" type="button" :class="outlineButton" :disabled="!!busy" @click="openReply(store.selected.subject)">Reply</button>
          <button v-if="!store.selected.is_spam" type="button" :class="outlineButton" :disabled="!!busy" @click="extractTasks(store.selected.id)">
            <LoaderCircle v-if="busy === 'tasks'" class="size-4 animate-spin" aria-hidden="true" />
            Create Task
          </button>
        </div>

        <div v-if="suggestions" class="rounded-card bg-paper-2 p-4">
          <h3 class="text-base font-semibold text-ink">Suggested tasks</h3>
          <p v-if="!suggestions.length" class="mt-1 text-sm text-muted">No tasks found in this email.</p>
          <ul v-else class="mt-2">
            <li v-for="(item, index) in suggestions" :key="index" class="flex flex-wrap items-center gap-2 border-b border-rule py-2 last:border-0">
              <input
                v-model="item.title"
                maxlength="255"
                autocomplete="off"
                :aria-label="`Task title ${index + 1}`"
                :disabled="item.added"
                class="h-9 min-w-0 flex-1 rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2"
              />
              <span class="rounded-full bg-paper-3 px-3 py-0.5 text-xs font-semibold capitalize text-ink-2">{{ item.priority }}</span>
              <span v-if="item.due_date" class="text-xs text-muted">Due {{ item.due_date.slice(0, 10) }}</span>
              <button type="button" :class="outlineButton" :disabled="item.added || !item.title.trim()" @click="addTask(store.selected.id, item)">
                {{ item.added ? 'Added' : 'Add' }}
              </button>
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
              <select
                id="reply-style"
                v-model="replyStyle"
                class="h-9 rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2"
              >
                <option value="formal">Formal</option>
                <option value="neutral">Neutral</option>
                <option value="friendly">Friendly</option>
              </select>
              <button type="button" :class="outlineButton" :disabled="!!busy" @click="generateReply(store.selected.id)">
                <LoaderCircle v-if="busy === 'reply'" class="size-4 animate-spin" aria-hidden="true" />
                {{ replyText ? 'Regenerate' : 'Generate' }}
              </button>
            </div>
          </div>
          <dl class="space-y-1 text-sm text-ink-2 [overflow-wrap:anywhere]">
            <div class="flex gap-2"><dt class="w-14 shrink-0 text-muted">To</dt><dd>{{ store.selected.sender }}</dd></div>
          </dl>
          <div class="flex items-center gap-2 text-sm">
            <label for="reply-subject" class="w-14 shrink-0 text-muted">Subject</label>
            <input
              id="reply-subject"
              v-model="replySubjectText"
              maxlength="255"
              autocomplete="off"
              :placeholder="replySubject(store.selected.subject)"
              class="h-9 min-w-0 flex-1 rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted"
            />
          </div>
          <textarea
            v-model="replyText"
            rows="8"
            maxlength="4000"
            aria-label="Reply text"
            placeholder="Write your reply or generate one with AI…"
            class="w-full rounded-2xl bg-paper p-3 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted"
          />
          <div class="flex flex-wrap justify-end gap-2">
            <button type="button" :class="outlineButton" :disabled="!!busy" @click="replyOpen = false">Cancel</button>
            <button type="button" :class="outlineButton" :disabled="!!busy || !replyText.trim()" @click="saveDraft(store.selected.id)">
              <LoaderCircle v-if="busy === 'draft'" class="size-4 animate-spin" aria-hidden="true" />
              Save draft
            </button>
            <PillButton :loading="busy === 'send'" :disabled="!!busy || !replyText.trim()" @click="confirmDialog?.showModal()">
              Send
            </PillButton>
          </div>
        </form>

        <dialog
          ref="confirmDialog"
          aria-labelledby="send-title"
          class="m-auto w-full max-w-md rounded-card overscroll-contain bg-paper p-0 text-ink backdrop:bg-ink/40"
          @click.self="confirmDialog?.close()"
        >
          <div class="p-6">
            <h2 id="send-title" class="text-lg font-semibold">Send this reply?</h2>
            <p class="mt-1 text-sm text-ink-2 [overflow-wrap:anywhere]">
              To {{ store.selected.sender }}. Subject: {{ subjectToSend() }}. Sent emails cannot be recalled.
            </p>
            <p class="mt-3 max-h-48 overflow-auto whitespace-pre-wrap rounded-2xl bg-paper-2 p-3 text-sm [overflow-wrap:anywhere]">{{ replyText }}</p>
            <div class="mt-4 flex justify-end gap-2">
              <button type="button" :class="outlineButton" @click="confirmDialog?.close()">Cancel</button>
              <PillButton @click="confirmSend(store.selected.id)">Send reply</PillButton>
            </div>
          </div>
        </dialog>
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
