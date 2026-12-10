import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { StreamError, streamChat } from '../services/agentStream'
import { getErrorMessage } from '../services/errors'
import type { Approval, ChatDone, ChatItem, Conversation, StoredMessage } from '../types/assistant'

export function toChatItems(messages: StoredMessage[]): ChatItem[] {
  const items: ChatItem[] = []
  for (const message of messages) {
    if (message.role === 'user' || message.role === 'assistant') {
      items.push(message.role === 'user' ? { kind: 'user', text: message.content } : { kind: 'assistant', text: message.content })
    } else if (message.role === 'tool_call') {
      items.push({ kind: 'tool', id: message.tool_call_id, name: message.tool_name ?? '', args: message.content, result: null })
    } else {
      const call = items.find((item) => item.kind === 'tool' && item.id === message.tool_call_id && item.result === null)
      if (call?.kind === 'tool') call.result = message.content
    }
  }
  return items
}

export const useAssistantStore = defineStore('assistant', () => {
  const conversations = ref<Conversation[]>([])
  const conversationsLoading = ref(false)
  const conversationsError = ref('')
  const activeId = ref<string | null>(null)
  const items = ref<ChatItem[]>([])
  const messagesLoading = ref(false)
  const messagesError = ref('')
  const approvals = ref<Approval[]>([])
  const sending = ref(false)
  const sendError = ref('')

  async function loadConversations() {
    conversationsLoading.value = true
    conversationsError.value = ''
    try {
      const { data } = await api.get<Conversation[]>('/agent/conversations')
      conversations.value = data
    } catch (e) {
      conversationsError.value = getErrorMessage(e, 'Could not load conversations.')
    } finally {
      conversationsLoading.value = false
    }
  }

  async function open(id: string) {
    activeId.value = id
    items.value = []
    approvals.value = []
    sendError.value = ''
    messagesLoading.value = true
    messagesError.value = ''
    try {
      const [messages, pending] = await Promise.all([
        api.get<StoredMessage[]>(`/agent/conversations/${id}/messages`),
        api.get<Approval[]>('/agent/approvals', { params: { status: 'pending' } }),
      ])
      if (activeId.value !== id) return
      items.value = toChatItems(messages.data)
      approvals.value = pending.data.filter((approval) => approval.conversation_id === id)
    } catch (e) {
      messagesError.value = getErrorMessage(e, 'Could not load this conversation.')
    } finally {
      messagesLoading.value = false
    }
  }

  function newChat() {
    activeId.value = null
    items.value = []
    approvals.value = []
    messagesError.value = ''
    sendError.value = ''
  }

  function lastAssistant() {
    const last = items.value[items.value.length - 1]
    if (last?.kind === 'assistant') return last
    const item: ChatItem = { kind: 'assistant', text: '' }
    items.value.push(item)
    return items.value[items.value.length - 1] as Extract<ChatItem, { kind: 'assistant' }>
  }

  function handle(event: string, data: Record<string, unknown>) {
    if (event === 'text') {
      lastAssistant().text += String(data.delta ?? '')
    } else if (event === 'tool_call') {
      items.value.push({ kind: 'tool', id: data.id as string | null, name: String(data.name), args: String(data.args), result: null })
    } else if (event === 'tool_result') {
      const call = items.value.find((item) => item.kind === 'tool' && item.id === data.id && item.result === null)
      if (call?.kind === 'tool') call.result = String(data.content)
    } else if (event === 'done') {
      const done = data as unknown as ChatDone
      lastAssistant().text = done.reply
      activeId.value = done.conversation_id
      approvals.value = done.approvals
    } else if (event === 'error') {
      throw new StreamError(String(data.detail ?? 'The assistant request failed.'), Number(data.status ?? 0))
    }
  }

  async function send(text: string) {
    const message = text.trim()
    if (!message || sending.value) return false
    sending.value = true
    sendError.value = ''
    const before = items.value.length
    items.value.push({ kind: 'user', text: message })
    try {
      let finished = false
      await streamChat({ message, ...(activeId.value ? { conversation_id: activeId.value } : {}) }, (event, data) => {
        handle(event, data)
        if (event === 'done') finished = true
      })
      if (!finished) throw new StreamError('The assistant stopped unexpectedly. Try again.', 0)
      await loadConversations()
      return true
    } catch (e) {
      items.value.splice(before)
      sendError.value = e instanceof StreamError ? e.message : 'Cannot reach the assistant. Check your connection.'
      return false
    } finally {
      sending.value = false
    }
  }

  async function resolve(id: string, action: 'approve' | 'reject') {
    const { data } = await api.post<{ approval: Approval; result: Record<string, unknown> | null }>(
      `/agent/approvals/${id}/${action}`,
    )
    approvals.value = approvals.value.filter((approval) => approval.id !== id)
    return data
  }

  async function remove(id: string) {
    await api.delete(`/agent/conversations/${id}`)
    conversations.value = conversations.value.filter((conversation) => conversation.id !== id)
    if (activeId.value === id) newChat()
  }

  return {
    conversations,
    conversationsLoading,
    conversationsError,
    activeId,
    items,
    messagesLoading,
    messagesError,
    approvals,
    sending,
    sendError,
    loadConversations,
    open,
    newChat,
    send,
    resolve,
    remove,
  }
})
