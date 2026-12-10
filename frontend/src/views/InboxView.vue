<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { ArrowLeft, Paperclip, RefreshCw } from '@lucide/vue'
import PillButton from '../components/PillButton.vue'
import { getErrorMessage } from '../services/errors'
import { useEmailsStore } from '../stores/emails'
import { useToastStore } from '../stores/toast'

const store = useEmailsStore()
const toast = useToastStore()
let timer: ReturnType<typeof setTimeout> | undefined

function senderName(sender: string) {
  const match = sender.match(/^\s*"?([^"<]+?)"?\s*<.+>\s*$/)
  return match ? match[1] : sender
}

function shortDate(iso: string) {
  const d = new Date(iso)
  const now = new Date()
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }
  const sameYear = d.getFullYear() === now.getFullYear()
  return d.toLocaleDateString([], sameYear ? { month: 'short', day: 'numeric' } : { dateStyle: 'medium' })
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
      <PillButton :loading="store.syncing" @click="sync">
        <RefreshCw v-if="!store.syncing" class="size-4" aria-hidden="true" />
        Sync Gmail
      </PillButton>
    </div>

    <div class="mt-4 flex flex-wrap items-center gap-3">
      <input
        v-model="store.filters.q"
        type="search"
        placeholder="Search mail"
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
    </div>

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
                  <Paperclip v-if="email.has_attachments" class="size-3.5" aria-label="Has attachments" />
                  {{ shortDate(email.received_at) }}
                </span>
              </div>
              <div class="truncate text-ink" :class="email.is_read ? '' : 'font-semibold'">
                {{ email.subject || '(no subject)' }}
              </div>
              <div class="truncate text-sm text-ink-2">{{ email.summary ?? email.snippet }}</div>
            </li>
          </ul>
          <p v-if="store.error" role="alert" class="mt-3 text-sm text-error">{{ store.error }}</p>
          <div v-if="store.hasMore" class="mt-4 text-center">
            <PillButton :loading="store.loading" @click="store.load(true)">Load more</PillButton>
          </div>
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
        </div>
        <div class="rounded-card bg-paper-2 p-4">
          <h3 class="text-base font-semibold text-ink">Preview</h3>
          <p class="mt-1 text-ink-2 [overflow-wrap:anywhere]">{{ store.selected.snippet || 'No preview available.' }}</p>
        </div>
        <div class="flex flex-wrap gap-2">
          <button type="button" disabled class="inline-flex h-9 items-center rounded-full px-5 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink disabled:opacity-50">AI Summary</button>
          <button type="button" disabled class="inline-flex h-9 items-center rounded-full px-5 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink disabled:opacity-50">Generate Reply</button>
          <button type="button" disabled class="inline-flex h-9 items-center rounded-full px-5 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink disabled:opacity-50">Create Task</button>
        </div>
        <p class="text-sm text-muted">AI features will be available in a later release.</p>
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
