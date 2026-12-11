import { describe, expect, it } from 'vitest'
import { plainText } from './text'

describe('plainText', () => {
  it('removes bold, italics, code and headings', () => {
    expect(plainText('**Tasks:** `get_tasks` and *more*')).toBe('Tasks: get_tasks and more')
    expect(plainText('## Title\ntext')).toBe('Title\ntext')
  })

  it('turns star bullets into hyphens and keeps hyphen lists', () => {
    expect(plainText('* one\n  * two\n- three')).toBe('- one\n  - two\n- three')
  })

  it('keeps a star used as multiplication', () => {
    expect(plainText('5*3 = 15 and 2 * 4 = 8')).toBe('5*3 = 15 and 2 * 4 = 8')
    expect(plainText('(2+1)*4 and a*b')).toBe('(2+1)*4 and a*b')
    expect(plainText('**Result:** 6*7')).toBe('Result: 6*7')
  })

  it('removes emphasis around words and numbers', () => {
    expect(plainText('This is *very* **important** and **42**.')).toBe('This is very important and 42.')
  })

  it('hides a half-streamed marker', () => {
    expect(plainText('Done **')).toBe('Done ')
  })
})
