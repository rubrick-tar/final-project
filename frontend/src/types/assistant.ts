export interface Conversation {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export interface StoredMessage {
  id: string
  role: 'user' | 'assistant' | 'tool_call' | 'tool'
  content: string
  tool_name: string | null
  tool_call_id: string | null
  created_at: string
}

export interface Approval {
  id: string
  conversation_id: string | null
  tool_name: string
  arguments: Record<string, unknown>
  status: 'pending' | 'approved' | 'rejected'
  created_at: string
  resolved_at: string | null
}

export type ChatItem =
  | { kind: 'user'; text: string }
  | { kind: 'assistant'; text: string }
  | { kind: 'tool'; id: string | null; name: string; args: string; result: string | null }

export interface ChatDone {
  conversation_id: string
  reply: string
  approvals: Approval[]
}
