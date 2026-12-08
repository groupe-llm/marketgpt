import type { EChartsOption, LineSeriesOption } from 'echarts'
import {
  colors,
  names,
  number,
  percent,
  strategies,
  variants,
  type Metrics,
  type Session,
  type Strategy,
  type Variant,
} from './experiment'

export function finite(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}
export function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? { ...value } : {}
}
type Scalar = number | null
type TrainingPoint = { loss: Scalar; lr: Scalar; grad: Scalar }

export function trainingSeries(logs: unknown) {
  const train = new Map<number, TrainingPoint>()
  const validation = new Map<number, number>()
  const epochs = new Map<number, number>()
  for (const row of Array.isArray(logs) ? logs : []) {
    const step = finite(row?.step)
    if (step === null) continue
    const loss = finite(row.loss),
      lr = finite(row.learning_rate),
      grad = finite(row.grad_norm)
    if (loss !== null || lr !== null || grad !== null) {
      const prev = train.get(step)
      train.set(step, {
        loss: loss ?? prev?.loss ?? null,
        lr: lr ?? prev?.lr ?? null,
        grad: grad ?? prev?.grad ?? null,
      })
    }
    const val = finite(row.eval_loss),
      epoch = finite(row.epoch)
    if (val !== null) validation.set(step, val)
    if (epoch !== null) epochs.set(step, epoch)
  }
  const sorted = (steps: Iterable<number>) => [...steps].sort((a, b) => a - b)
  const steps = sorted(train.keys()),
    evalSteps = sorted(validation.keys())
  const points = steps.map((s) => train.get(s)!)
  const epochBoundaries: number[] = []
  let completed = 0
  for (const step of sorted(epochs.keys())) {
    const epoch = Math.floor(epochs.get(step)!)
    if (epoch > completed) {
      epochBoundaries.push(step)
      completed = epoch
    }
  }
  return {
    steps,
    loss: points.map((p) => p.loss),
    evalSteps,
    evalLoss: evalSteps.map((s) => validation.get(s)!),
    lr: points.map((p) => p.lr),
    grad: points.map((p) => p.grad),
    epochBoundaries,
  }
}

export function ema(values: Scalar[], alpha = 0.1): Scalar[] {
  let previous: Scalar = null
  return values.map((value) => {
    if (value === null) return null
    previous = previous === null ? value : alpha * value + (1 - alpha) * previous
    return previous
  })
}

const directions = ['up', 'down', 'flat']
const observedLabels = ['Hausse', 'Baisse', 'Stable']
const predictedLabels = [...observedLabels, 'Aucune']
type DirectionDay = Pick<Session, 'observed'> & {
  fixed?: Partial<Record<Variant, { checks?: { direction?: unknown } }>>
}
function directionIndex(value: unknown) {
  return typeof value === 'string' ? directions.indexOf(value) : -1
}

export function confusionCounts(days: DirectionDay[], variant: Variant): number[][] {
  const counts = directions.map(() => predictedLabels.map(() => 0))
  for (const day of days) {
    const row = directionIndex(day.observed),
      col = directionIndex(day.fixed?.[variant]?.checks?.direction)
    if (row !== -1) counts[row][col === -1 ? directions.length : col]++
  }
  return counts
}

/** Comme l'exactitude du rapport, le dénominateur ne comprend que les directions prédites. */
export function rollingAccuracy(days: DirectionDay[], variant: Variant, window = 20): Scalar[] {
  if (!Number.isInteger(window) || window < 1) throw RangeError('Fenêtre invalide')
  const scores = days.map((day) => {
    const prediction = day.fixed?.[variant]?.checks?.direction
    return directionIndex(prediction) < 0 || directionIndex(day.observed) < 0
      ? null
      : Number(prediction === day.observed)
  })
  let hits = 0,
    predicted = 0
  return scores.map((score, i) => {
    if (score !== null) {
      hits += score
      predicted++
    }
    const expired = scores[i - window]
    if (expired != null) {
      hits -= expired
      predicted--
    }
    return i + 1 >= window && predicted ? hits / predicted : null
  })
}

type TrainingSeries = ReturnType<typeof trainingSeries>
const legend = { type: 'scroll', left: 0, right: 46, top: 0 } as const
const grid = { left: 52, right: 22, top: 48, bottom: 52 }
const stepAxis = {
  type: 'value',
  minInterval: 1,
  name: 'Pas d’optimisation',
  nameLocation: 'middle',
  nameGap: 30,
} as const
const tooltip = { trigger: 'axis', renderMode: 'richText', confine: true } as const
function line(
  name: string,
  steps: number[],
  values: Scalar[],
  color: string,
  log = false,
): LineSeriesOption {
  return {
    name,
    type: 'line',
    color,
    showSymbol: values.filter((v) => v !== null).length <= 1,
    symbolSize: 6,
    data: steps.map((step, i) => [
      step,
      values[i] === null || (log && values[i]! <= 0) ? '-' : values[i]!,
    ]),
  }
}

export function lossOption(
  s: TrainingSeries,
  log = false,
  comparison?: { name: string; series: TrainingSeries },
): EChartsOption {
  const raw = line('Entraînement brut', s.steps, s.loss, '#89b3ff', log)
  const smooth = line('Entraînement (EMA)', s.steps, ema(s.loss), '#89b3ff', log)
  const val = line('Validation', s.evalSteps, s.evalLoss, '#64d8bc', log)
  raw.lineStyle = { width: 1, opacity: 0.4 }
  smooth.lineStyle = { width: 3 }
  smooth.markLine = {
    silent: true,
    symbol: 'none',
    label: { show: false },
    lineStyle: { type: 'dotted' },
    data: s.epochBoundaries.map((xAxis) => ({ xAxis })),
  }
  val.showSymbol = true
  const series = [raw, smooth, val]
  if (comparison) {
    const c = comparison.series
    const train = line(`Entraînement · ${comparison.name}`, c.steps, c.loss, '#f2b866', log)
    const evalLine = line(
      `Validation · ${comparison.name}`,
      c.evalSteps,
      c.evalLoss,
      '#d69cea',
      log,
    )
    evalLine.showSymbol = true
    for (const overlay of [train, evalLine]) {
      overlay.lineStyle = { type: 'dashed' }
      series.push(overlay)
    }
  }
  return {
    legend: { ...legend, formatter: (name: string) => name.replace(' (rang ', '\n(rang ') },
    grid,
    tooltip,
    xAxis: stepAxis,
    yAxis: { type: log ? 'log' : 'value', scale: true },
    series,
  }
}

export function scalarOption(steps: number[], values: Scalar[], label: string): EChartsOption {
  return {
    grid: { ...grid, left: 70 },
    tooltip,
    xAxis: stepAxis,
    yAxis: {
      type: 'value',
      axisLabel: {
        formatter: (v: number) => (v && Math.abs(v) < 0.001 ? v.toExponential(1) : String(v)),
      },
    },
    series: [line(label, steps, values, '#89b3ff')],
  }
}

export function confusionOption(
  counts: number[][],
  max = Math.max(1, ...counts.flat()),
): EChartsOption {
  const data = counts.flatMap((row, y) => {
    const total = row.reduce((a, b) => a + b, 0)
    return row.map((count, x) => ({
      value: [x, y, count],
      tooltip: {
        formatter: `${observedLabels[y]} observée → ${predictedLabels[x]} prédite\n${count} / ${total} séances · ${percent(total ? count / total : null)}`,
      },
    }))
  })
  return {
    grid: { left: 55, right: 12, top: 32, bottom: 44 },
    xAxis: {
      type: 'category',
      data: predictedLabels,
      name: 'Direction prédite',
      nameLocation: 'middle',
      nameGap: 26,
    },
    yAxis: { type: 'category', data: observedLabels, inverse: true },
    visualMap: { min: 0, max, show: false, inRange: { color: ['#23313c', '#147462'] } },
    tooltip: { renderMode: 'richText', confine: true },
    series: [
      {
        type: 'heatmap',
        data,
        label: { show: true, color: '#fff', formatter: (p) => String((p.value as number[])[2]) },
        itemStyle: { borderWidth: 1, borderColor: '#162129' },
      },
    ],
  }
}

export function rollingOption(days: Session[]): EChartsOption {
  return {
    legend,
    grid,
    tooltip,
    xAxis: { type: 'category', data: days.map((d) => d.day), boundaryGap: false },
    yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value} %' } },
    series: variants.map((v) => ({
      type: 'line',
      name: names[v],
      color: colors[v],
      lineStyle: { width: v === 'original' ? 3 : 2, type: v === 'original' ? 'solid' : 'dashed' },
      showSymbol: true,
      symbolSize: 4,
      tooltip: { valueFormatter: (n) => `${number(finite(n))} %` },
      data: rollingAccuracy(days, v).map((a) => (a === null ? '-' : a * 100)),
      markLine:
        v === 'original'
          ? {
              silent: true,
              symbol: 'none',
              lineStyle: { type: 'dashed', color: '#b8c5ce' },
              label: { show: false },
              data: [{ yAxis: 50 }],
            }
          : undefined,
    })),
  }
}

const measures = [
  ['total_return', 'Rendement (%)'],
  ['sharpe', 'Sharpe'],
  ['max_drawdown', 'Repli max. (%)'],
  ['volatility', 'Volatilité (%)'],
] as const
export function metricBarsOption(metrics: Partial<Record<Strategy, Metrics>>): EChartsOption {
  return {
    legend,
    grid,
    tooltip,
    xAxis: {
      type: 'category',
      data: measures.map(([, label]) => label),
      axisLabel: { interval: 0, overflow: 'break', width: 72 },
    },
    yAxis: { type: 'value' },
    series: strategies.map((s) => ({
      type: 'bar',
      name: names[s],
      color: colors[s],
      tooltip: {
        valueFormatter: (value, i) =>
          finite(value) === null ? '—' : number(finite(value)) + (i === 1 ? '' : ' %'),
      },
      data: measures.map(([key]) => {
        const n = finite(metrics[s]?.[key])
        return n === null ? '-' : key === 'sharpe' ? n : n * 100
      }),
    })),
  }
}
