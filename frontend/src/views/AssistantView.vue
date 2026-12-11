<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { LoaderCircle, Plus, Send, Trash2, Wrench } from '@lucide/vue'
import PillButton from '../components/PillButton.vue'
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
const deleteDialog = ref<HTMLDialogElement | null>(null)
const deleteTarget = ref<Conversation | null>(null)

const outlineButton =
  'inline-flex h-9 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink press hover:bg-paper-3 disabled:opacity-50'

const toolLabels: Record<string, string> = {
  search_emails: 'Searched emails',
  get_email_details: 'Opened an email',
  summarize_email: 'Summarized an email',
  generate_reply: 'Wrote a reply',
  save_email_draft: 'Proposed a draft',
  find_followups: 'Checked follow-ups',
  extract_tasks: 'Looked for tasks',
  create_task: 'Created tasks',
  get_tasks: 'Read tasks',
  update_task: 'Updated a task',
}


function approvalTitle(approval: Approval) {
  if (approval.tool_name === 'save_email_draft') return 'Save this reply as a Gmail draft?'
  if (approval.tool_name === 'create_task') return 'Create these tasks?'
  return `Allow ${approval.tool_name}?`
}

function approvalTasks(approval: Approval) {
  const tasks = approval.arguments.tasks
  return Array.isArray(tasks) ? tasks.map((task) => String((task as { title?: unknown }).title ?? '')) : []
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
  deleteDialog.value?.showModal()
}

async function confirmDelete() {
  const conversation = deleteTarget.value
  deleteDialog.value?.close()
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
        <button type="button" :class="outlineButton" :disabled="store.sending" @click="store.newChat()">
          <Plus class="size-4" aria-hidden="true" />
          New
        </button>
      </div>

      <div v-if="store.conversationsLoading && !store.conversations.length" class="mt-4 animate-pulse space-y-3" aria-label="Loading conversations">
        <div v-for="n in 4" :key="n" class="h-4 rounded-full bg-paper-3" />
      </div>
      <div v-else-if="store.conversationsError && !store.conversations.length" class="mt-4 text-sm">
        <p role="alert" class="text-error">{{ store.conversationsError }}</p>
        <button type="button" class="mt-2 font-semibold text-accent-deep underline" @click="store.loadConversations()">Try again</button>
      </div>
      <p v-else-if="!store.conversations.length" class="mt-4 text-sm text-muted">No conversations yet.</p>
      <ul v-else class="mt-4" aria-label="Conversations">
        <li v-for="conversation in store.conversations" :key="conversation.id" class="flex items-center gap-1">
          <button
            type="button"
            class="block min-w-0 flex-1 truncate rounded-full px-3 py-2 text-left text-sm hover:bg-paper-3"
            :class="conversation.id === store.activeId ? 'bg-paper-3 font-semibold text-ink' : 'text-ink-2'"
            :disabled="store.sending"
            @click="store.open(conversation.id)"
          >
            {{ conversation.title || 'Untitled' }}
          </button>
          <button
            type="button"
            class="grid size-8 shrink-0 place-items-center rounded-full text-muted hover:bg-paper-3 hover:text-error disabled:opacity-50"
            :aria-label="`Delete conversation ${conversation.title || 'Untitled'}`"
            :disabled="store.sending"
            @click="askDelete(conversation)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </aside>

    <div class="flex min-h-[70vh] min-w-0 min-[60rem]:min-h-0 flex-col rounded-card bg-paper-2 p-4">
      <div ref="thread" class="flex-1 space-y-3 overflow-y-auto" aria-live="polite" :aria-busy="store.sending">
        <div v-if="store.messagesLoading" class="animate-pulse space-y-3" aria-label="Loading messages">
          <div class="ml-auto h-10 w-1/2 rounded-2xl bg-paper-3" />
          <div class="h-16 w-3/4 rounded-2xl bg-paper-3" />
        </div>
        <div v-else-if="store.messagesError" class="p-4">
          <p role="alert" class="text-sm text-error">{{ store.messagesError }}</p>
          <PillButton class="mt-3" @click="store.activeId && store.open(store.activeId)">Try again</PillButton>
        </div>
        <div v-else-if="!store.items.length" class="py-12 text-center">
          <h2 class="text-lg font-semibold text-ink">Ask about your mail and tasks</h2>
          <p class="mt-1 text-sm text-ink-2">For example: “Find emails with tasks and add them to my task list.”</p>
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
        <ul v-else-if="approval.tool_name === 'create_task'" class="mt-2 list-disc pl-5 text-sm text-ink-2">
          <li v-for="(title, index) in approvalTasks(approval)" :key="index" class="[overflow-wrap:anywhere]">{{ title }}</li>
        </ul>
        <div class="mt-3 flex justify-end gap-2">
          <button type="button" :class="outlineButton" :disabled="!!resolving" @click="resolve(approval, 'reject')">Reject</button>
          <PillButton :loading="resolving === approval.id" :disabled="!!resolving" @click="resolve(approval, 'approve')">Approve</PillButton>
        </div>
      </div>

      <p v-if="store.sendError" role="alert" class="mt-3 text-sm text-error">{{ store.sendError }}</p>
      <form class="mt-3 flex items-end gap-2" @submit.prevent="send">
        <textarea
          v-model="draft"
          rows="2"
          maxlength="4000"
          aria-label="Message"
          placeholder="Message the assistant…"
          class="min-w-0 flex-1 resize-none rounded-2xl bg-paper p-3 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted"
          @keydown="onKeydown"
        />
        <PillButton type="submit" :loading="store.sending" :disabled="!draft.trim()">
          <Send class="size-4" aria-hidden="true" />
          Send
        </PillButton>
      </form>
    </div>

    <dialog ref="deleteDialog" aria-labelledby="delete-chat-title" class="m-auto w-full max-w-md rounded-card overscroll-contain bg-paper p-0 text-ink backdrop:bg-ink/40" @click.self="deleteDialog?.close()">
      <div class="p-6">
        <h2 id="delete-chat-title" class="text-lg font-semibold">Delete this conversation?</h2>
        <p class="mt-1 text-sm text-ink-2 [overflow-wrap:anywhere]">{{ deleteTarget?.title || 'Untitled' }}</p>
        <p class="mt-2 text-sm text-muted">Its messages and pending approvals will be removed.</p>
        <div class="mt-4 flex justify-end gap-2">
          <button type="button" :class="outlineButton" @click="deleteDialog?.close()">Cancel</button>
          <PillButton @click="confirmDelete">Delete</PillButton>
        </div>
      </div>
    </dialog>
  </section>
</template>
