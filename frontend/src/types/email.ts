export interface Email {
  id: string
  connected_account_id: string
  thread_id: string | null
  sender: string
  subject: string
  snippet: string
  received_at: string
  has_attachments: boolean
  is_read: boolean
  is_spam: boolean
  summary: string | null
  category: string | null
  priority: 'High' | 'Medium' | 'Low' | null
}

export interface EmailPage {
  items: Email[]
  total: number
  limit: number
  offset: number
}

export interface EmailFilters {
  q: string
  unreadOnly: boolean
  attachmentsOnly: boolean
  spamOnly: boolean
  sender: string
  category: string
  priority: string
  from: string
  to: string
}

export const CATEGORIES = ['Work', 'Personal', 'Finance', 'Newsletter', 'Promotion', 'Notification', 'Other']
export const PRIORITIES = ['High', 'Medium', 'Low']

export interface ClassifyBatchResult {
  classified: number
  failed: number
  remaining: number
  stopped_by_limit: boolean
}

export type ReplyStyle = 'formal' | 'neutral' | 'friendly'
