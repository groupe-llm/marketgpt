export type Candle = [number, number, number, number] // open, close, low, high (ECharts)
export type ChartSeries = {
  name: string
  values: (number | null)[]
  kind?: 'line' | 'step' | 'bar' | 'point' | 'candle'
  candles?: (Candle | null)[]
  color?: string
  dashed?: boolean
  markers?: number[]
}
export const palette = ['#5285DF', '#16A085', '#D39A38', '#9299A5', '#A78BFA', '#38BDF8']
export function chartColor(name: string, index: number): string {
  if (/sp[yY] passif|benchmark/i.test(name)) return palette[3]
  if (/original/i.test(name)) return palette[0]
  if (/spécialisé|specialized|fine.tuned/i.test(name)) return palette[1]
  if (/professeur|teacher/i.test(name)) return palette[2]
  return palette[index % palette.length]
}
export const finite = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null
export function formatChartValue(value: unknown, unit: string): string {
  const v = finite(value)
  if (v === null) return '—'
  if (unit === 'USD')
    return new Intl.NumberFormat('fr-FR', {
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 2,
    }).format(v)
  const n = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 3 }).format(v)
  return unit ? n + ' ' + unit : n
}
export function candle(bar: {
  open?: unknown
  close?: unknown
  low?: unknown
  high?: unknown
}): Candle | null {
  const o = finite(bar.open),
    c = finite(bar.close),
    l = finite(bar.low),
    h = finite(bar.high)
  return o !== null &&
    c !== null &&
    l !== null &&
    h !== null &&
    l <= Math.min(o, c) &&
    h >= Math.max(o, c)
    ? [o, c, l, h]
    : null
}
export function movingAverage(values: number[], window: number): (number | null)[] {
  return values.map((_, i) =>
    i + 1 < window ? null : values.slice(i + 1 - window, i + 1).reduce((a, b) => a + b, 0) / window,
  )
}
export function rsi(values: number[], period = 14): (number | null)[] {
  let gain = 0,
    loss = 0
  return values.map((v, i) => {
    if (!i) return null
    const change = v - values[i - 1]
    if (i <= period) {
      gain += Math.max(change, 0) / period
      loss += Math.max(-change, 0) / period
    } else {
      gain = (gain * (period - 1) + Math.max(change, 0)) / period
      loss = (loss * (period - 1) + Math.max(-change, 0)) / period
    }
    if (i < period) return null
    return loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss)
  })
}
export function rollingVolatility(values: number[], window = 20): (number | null)[] {
  return values.map((_, i) => {
    if (i < window) return null
    const returns = values
      .slice(i - window + 1, i + 1)
      .map((v, j) => v / values[i - window + j] - 1)
    if (returns.some((v) => !Number.isFinite(v))) return null
    const mean = returns.reduce((a, b) => a + b, 0) / returns.length
    return 100 * Math.sqrt((252 * returns.reduce((a, b) => a + (b - mean) ** 2, 0)) / (window - 1))
  })
}
const quote = (v: string) => '"' + (/^[=+@-]/.test(v) ? "'" + v : v).replaceAll('"', '""') + '"'
export function makeCsv(dates: string[], series: ChartSeries[]): string {
  const header = [
    'Observation',
    ...series.flatMap((s) =>
      s.kind === 'candle'
        ? ['Open', 'Close', 'Low', 'High'].map((k) => s.name + ' ' + k)
        : [s.name],
    ),
  ]
  return [
    header.map(quote).join(','),
    ...dates.map((d, i) =>
      [
        quote(d),
        ...series.flatMap((s) =>
          s.kind === 'candle'
            ? (s.candles?.[i] ?? [null, null, null, null]).map((v) => String(finite(v) ?? ''))
            : [String(finite(s.values[i]) ?? '')],
        ),
      ].join(','),
    ),
  ].join('\r\n')
}
export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
