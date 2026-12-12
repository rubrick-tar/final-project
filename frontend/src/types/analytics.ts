export interface EmailStats {
  total: number
  unread: number
  spam: number
  last_30_days: number
}

export interface AgentStats {
  runs: number
  errors: number
  error_rate: number
  avg_duration_ms: number | null
}
