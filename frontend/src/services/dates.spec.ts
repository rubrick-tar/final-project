import { describe, expect, it } from 'vitest'
import { dayOf, fromInputDay, isOverdue, isPastDay, localDay, toInputDay } from './dates'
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

  it('tells past days from today and the future', () => {
    expect(isPastDay('2000-01-01')).toBe(true)
    expect(isPastDay(localDay(new Date()))).toBe(false)
    expect(isPastDay('2999-01-01')).toBe(false)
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

  it('shows the day before the month in the form field', () => {
    expect(toInputDay('2030-01-15')).toBe('15.01.2030')
    expect(toInputDay('')).toBe('')
  })

  it('reads a day typed as day, month, year', () => {
    expect(fromInputDay('05.03.2030')).toBe('2030-03-05')
    expect(fromInputDay('5/3/2030')).toBe('2030-03-05')
    expect(fromInputDay('31.02.2030')).toBeNull()
    expect(fromInputDay('2030-03-05')).toBeNull()
  })
})
