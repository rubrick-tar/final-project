import { describe, expect, it } from 'vitest'
import { dayOf, isOverdue, localDay } from './dates'
import type { Task } from '../types/task'

function task(due: string | null, status: Task['status'] = 'todo'): Task {
  return {
    id: '1',
    source_email_id: null,
    title: 'T',
    description: null,
    priority: 'medium',
    status,
    due_date: due,
    created_at: '',
    updated_at: '',
  }
}

describe('dates', () => {
  it('reads the due day from the ISO date', () => {
    expect(dayOf(task('2030-01-15T00:00:00Z'))).toBe('2030-01-15')
    expect(dayOf(task(null))).toBe('')
  })

  it('marks past open tasks as overdue', () => {
    expect(isOverdue(task('2000-01-01T00:00:00Z'))).toBe(true)
    expect(isOverdue(task('2000-01-01T00:00:00Z', 'done'))).toBe(false)
    expect(isOverdue(task('2999-01-01T00:00:00Z'))).toBe(false)
    expect(isOverdue(task(null))).toBe(false)
  })

  it('does not mark a task due today as overdue', () => {
    expect(isOverdue(task(`${localDay(new Date())}T00:00:00Z`))).toBe(false)
  })
})
