import { describe, expect, it } from 'vitest'
import { errorMessage } from './errors'

describe('errorMessage', () => {
  it('returns string details as is', () => {
    expect(errorMessage('Expérience introuvable')).toBe('Expérience introuvable')
  })

  it('flattens FastAPI validation issues without the body prefix', () => {
    const detail = [
      { loc: ['body', 'fee_bps'], msg: 'Input should be less than 100' },
      { loc: ['body'], msg: 'Field required' },
    ]
    expect(errorMessage(detail)).toBe('fee_bps : Input should be less than 100 · Field required')
  })

  it('returns null when nothing is usable', () => {
    expect(errorMessage(undefined)).toBeNull()
    expect(errorMessage('  ')).toBeNull()
    expect(errorMessage([])).toBeNull()
  })
})
