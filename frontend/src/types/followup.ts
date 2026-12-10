export interface FollowUp {
  id: string
  reason: string
  created_at: string
  email_id: string
  sender: string
  subject: string
  snippet: string | null
  received_at: string
}
