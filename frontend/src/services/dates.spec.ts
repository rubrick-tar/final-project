import { describe, expect, it } from 'vitest'
import { fromInputDay, localDay, toInputDay } from './dates'

describe('dates', () => {
  it('formats the local day as an ISO date', () => {
    expect(localDay(new Date(2030, 0, 15))).toBe('2030-01-15')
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
