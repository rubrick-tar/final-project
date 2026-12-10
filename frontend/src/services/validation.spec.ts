import { describe, expect, it } from 'vitest'
import { validatePassword } from './validation'

describe('validatePassword', () => {
  it('accepts a strong password', () => {
    expect(validatePassword('Secret-password-1')).toBeNull()
  })

  it('rejects short passwords', () => {
    expect(validatePassword('Short1a')).toMatch(/at least 12/)
  })

  it('rejects too long passwords', () => {
    expect(validatePassword('Aa1' + 'x'.repeat(130))).toMatch(/at most 128/)
  })

  it('requires an uppercase letter', () => {
    expect(validatePassword('secret-password-1')).toMatch(/uppercase/)
  })

  it('requires a lowercase letter', () => {
    expect(validatePassword('SECRET-PASSWORD-1')).toMatch(/lowercase/)
  })

  it('requires a digit', () => {
    expect(validatePassword('Secret-password-x')).toMatch(/digit/)
  })
})
