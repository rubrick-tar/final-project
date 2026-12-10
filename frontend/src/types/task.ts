export type TaskStatus = 'todo' | 'in_progress' | 'done'
export type TaskPriority = 'low' | 'medium' | 'high'

export interface Task {
  id: string
  source_email_id: string | null
  title: string
  description: string | null
  priority: TaskPriority
  status: TaskStatus
  due_date: string | null
  created_at: string
  updated_at: string
}

export interface TaskInput {
  title: string
  description: string | null
  priority: TaskPriority
  due_date: string | null
}

export interface TaskSuggestion {
  title: string
  description: string | null
  priority: TaskPriority
  due_date: string | null
}
