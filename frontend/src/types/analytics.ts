export interface TaskStats {
  total: number
  overdue: number
  by_status: Record<string, number>
  by_priority: Record<string, number>
}

export interface EmailStats {
  total: number
  unread: number
  spam: number
  unclassified: number
  last_30_days: number
  by_category: Record<string, number>
  by_priority: Record<string, number>
}

export interface AgentStats {
  runs: number
  errors: number
  error_rate: number
  avg_duration_ms: number | null
}
