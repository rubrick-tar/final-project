import type { Task } from '../types/task'

export function localDay(date: Date) {
  return date.toLocaleDateString('en-CA')
}

export function dayOf(task: Task) {
  return task.due_date ? task.due_date.slice(0, 10) : ''
}

export function isOverdue(task: Task) {
  const day = dayOf(task)
  return task.status !== 'done' && day !== '' && day < localDay(new Date())
}

export function formatDay(day: string) {
  return new Date(`${day}T00:00:00`).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })
}
