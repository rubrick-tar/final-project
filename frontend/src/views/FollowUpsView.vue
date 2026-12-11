<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Check } from '@lucide/vue'
import PillButton from '../components/PillButton.vue'
import { getErrorMessage } from '../services/errors'
import { useEmailsStore } from '../stores/emails'
import { useFollowUpsStore } from '../stores/followups'
import { useToastStore } from '../stores/toast'

const store = useFollowUpsStore()
const emails = useEmailsStore()
const toast = useToastStore()
const router = useRouter()

function senderName(sender: string) {
  const match = sender.match(/^\s*"?([^"<]+?)"?\s*<.+>\s*$/)
  return match ? match[1] : sender
}

function shortDate(iso: string) {
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

async function open(emailId: string) {
  emails.select(emailId)
  await router.push('/inbox')
}

async function resolve(id: string) {
  try {
    await store.resolve(id)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not mark as done.'), 'error')
  }
}

onMounted(() => store.load())
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Follow-ups</h1>
    <p class="mt-1 text-sm text-ink-2">Emails that ask for a reply and have not been answered yet.</p>

    <div v-if="store.loading && !store.items.length" class="mt-4 animate-pulse space-y-4 py-4" aria-label="Loading follow-ups">
      <div v-for="n in 4" :key="n" class="space-y-2 border-b border-rule pb-4">
        <div class="h-3.5 w-1/3 rounded-full bg-paper-3" />
        <div class="h-3.5 w-3/4 rounded-full bg-paper-3" />
      </div>
    </div>

    <div v-else-if="store.error && !store.items.length" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load follow-ups</h2>
      <p role="alert" class="mt-1 text-sm text-error">{{ store.error }}</p>
      <PillButton class="mt-4" :loading="store.loading" @click="store.load()">Try again</PillButton>
    </div>

    <div v-else-if="!store.items.length" class="py-12 text-center">
      <h2 class="text-lg font-semibold text-ink">Nothing to follow up on</h2>
      <p class="mt-1 text-sm text-ink-2">Sync your mail in Inbox to find emails that are waiting for a reply.</p>
    </div>

    <ul v-else class="mt-4" aria-label="Follow-ups">
      <li v-for="item in store.items" :key="item.id" class="flex items-start gap-3 border-b border-rule px-3 py-3">
        <button type="button" class="min-w-0 flex-1 text-left" @click="open(item.email_id)">
          <span class="flex items-center justify-between gap-3 text-sm text-muted">
            <span class="min-w-0 truncate font-medium text-ink">{{ senderName(item.sender) }}</span>
            <span class="shrink-0">{{ shortDate(item.received_at) }}</span>
          </span>
          <span class="mt-1 block truncate text-ink">{{ item.subject || '(no subject)' }}</span>
          <span class="mt-1 block truncate text-sm text-ink-2">{{ item.snippet }}</span>
          <span class="mt-2 inline-block rounded-full bg-accent-soft px-3 py-0.5 text-xs font-semibold text-accent-deep">
            {{ item.reason }}
          </span>
        </button>
        <button
          type="button"
          class="inline-flex h-9 shrink-0 items-center gap-2 rounded-full px-4 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink press hover:bg-paper-3"
          @click="resolve(item.id)"
        >
          <Check class="size-4" aria-hidden="true" />
          Done
        </button>
      </li>
    </ul>
  </section>
</template>
