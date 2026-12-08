import { describe, expect, it } from 'vitest'
import { candle, chartColor, finite, makeCsv, movingAverage, rollingVolatility, rsi } from './data'

describe('chart data', () => {
  it('does not replace missing or nonfinite observations with zero', () => {
    expect(finite(null)).toBeNull()
    expect(finite(Number.NaN)).toBeNull()
    expect(finite(Number.POSITIVE_INFINITY)).toBeNull()
    expect(finite('2')).toBeNull()
    expect(finite(0)).toBe(0)
  })

  it('requires complete and internally consistent OHLC', () => {
    expect(candle({ open: 10, close: 11 })).toBeNull()
    expect(candle({ open: 10, close: 11, low: 12, high: 13 })).toBeNull()
    expect(candle({ open: 10, close: 11, low: 9, high: 13 })).toEqual([10, 11, 9, 13])
  })

  it('uses only observations through the selected time for indicators', () => {
    const prices = [1, 2, 3, 4, 5]
    expect(movingAverage(prices, 3)).toEqual([null, null, 2, 3, 4])
    expect(movingAverage([...prices, 1000], 3).slice(0, 5)).toEqual(movingAverage(prices, 3))
    expect(rsi(prices, 2)).toEqual([null, null, 100, 100, 100])
    expect(rsi([2, 2, 2], 2)).toEqual([null, null, 50])
    expect(rollingVolatility([1, 2, 4], 2)).toEqual([null, null, 0])
  })

  it('keeps stable model colors across the application', () => {
    expect(chartColor('Qwen spécialisé', 0)).toBe('#16A085')
    expect(chartColor('Qwen original', 2)).toBe('#5285DF')
    expect(chartColor('SPY passif', 0)).toBe('#9299A5')
  })

  it('exports complete observations and keeps missing values empty', () => {
    expect(makeCsv(['2025-01-02', '2025-01-03'], [{ name: 'Model', values: [0, null] }])).toBe(
      '"Observation","Model"\r\n"2025-01-02",0\r\n"2025-01-03",',
    )
    expect(
      makeCsv(['d'], [{ name: 'SPY', kind: 'candle', values: [11], candles: [[10, 11, 9, 12]] }]),
    ).toContain('"d",10,11,9,12')
    expect(makeCsv(['=1+1'], [{ name: '@formula', values: [1] }])).toContain('"\'=1+1",1')
  })
})
