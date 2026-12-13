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
}

export interface EmailDetail extends Email {
  body: string | null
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
  from: string
  to: string
}

export type ReplyStyle = 'formal' | 'neutral' | 'friendly'
