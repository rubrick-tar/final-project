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

export function isPastDay(day: string) {
  return day < localDay(new Date())
}

export function formatDay(day: string) {
  return new Date(`${day}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function toInputDay(day: string) {
  const [year, month, date] = day.split('-')
  return day ? `${date}.${month}.${year}` : ''
}

export function fromInputDay(text: string) {
  const match = text.trim().match(/^(\d{1,2})[./](\d{1,2})[./](\d{4})$/)
  if (!match) return null
  const [, d, m, y] = match
  const day = `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`
  const parsed = new Date(`${day}T00:00:00Z`)
  return parsed.toISOString().slice(0, 10) === day ? day : null
}
