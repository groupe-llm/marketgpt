import { describe, expect, it } from 'vitest'
import { codeLabel, money, number, percent } from './experiment'

const nbsp = (s: string) => s.replace(/\s/g, ' ')

describe('formatters', () => {
  it('uses French number formatting and placeholders', () => {
    expect(nbsp(number(1234.5))).toBe('1 234,50')
    expect(nbsp(percent(0.0123))).toBe('1,23 %')
    expect(nbsp(money(10))).toBe('10,00 $')
    expect(number(null)).toBe('—')
    expect(percent(undefined)).toBe('—')
  })
})

describe('codeLabel', () => {
  it('keeps legacy commit strings', () => {
    expect(codeLabel('abc123')).toBe('abc123')
  })

  it('describes source identity', () => {
    const label = codeLabel({ commit: 'abc123', dirty: true, source_sha: '0123456789abcdef' })
    expect(label).toBe('abc123 (modifications locales) · sources 0123456789ab')
  })
})
