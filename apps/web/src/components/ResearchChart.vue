<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { connect, init, use, type ECharts } from 'echarts/core'
import { BarChart, CandlestickChart, LineChart } from 'echarts/charts'
import {
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'
import {
  chartColor,
  finite,
  formatChartValue,
  makeCsv,
  saveBlob,
  type ChartSeries,
} from '../visualization/data'

use([
  BarChart,
  CandlestickChart,
  LineChart,
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  CanvasRenderer,
])

const props = withDefaults(
  defineProps<{
    dates: string[]
    series: ChartSeries[]
    palette?: string[]
    unit?: string
    markers?: number[]
    label: string
    group?: string
    bounds?: [number, number]
    baseline?: number
    horizontal?: boolean
    compact?: boolean
    cutoff?: string
    presentation?: boolean
  }>(),
  { unit: 'USD' },
)
const emit = defineEmits<{ select: [date: string] }>()
const host = ref<HTMLElement>()
const frame = ref<HTMLElement>()
const expanded = ref(false)
const selected = ref(0)
const scale = ref<'value' | 'log'>('value')
const error = ref('')
let chart: ECharts | undefined
let observer: ResizeObserver | undefined
let lastGroup = ''
let lastHorizontal = false
let lastScale = ''
let lastDateSet = ''
const valid = computed(() =>
  props.series.some(
    (s) =>
      s.values.some((v) => finite(v) !== null) ||
      s.candles?.some((v) => v !== null && v.every((n) => finite(n) !== null)),
  ),
)
const canLog = computed(
  () =>
    !props.horizontal &&
    !props.bounds &&
    props.baseline === undefined &&
    props.series.every(
      (s) =>
        s.values.every((v) => v === null || (finite(v) !== null && v > 0)) &&
        (s.candles ?? []).every((v) => v === null || v.every((n) => n > 0)),
    ) &&
    valid.value,
)
const valueText = (value: unknown) => formatChartValue(value, props.unit)
function syncGroup() {
  if (!chart) return
  const group = props.group ?? ''
  if (group !== lastGroup) {
    chart.group = group
    if (group) connect(group)
    lastGroup = group
  }
}
function draw() {
  if (!chart || !host.value) return
  try {
    const css = getComputedStyle(host.value)
    const ink =
      css.getPropertyValue('--text-2').trim() || css.getPropertyValue('--muted').trim() || css.color
    const grid =
      css.getPropertyValue('--line').trim() ||
      css.getPropertyValue('--border').trim() ||
      '#8190a333'
    const bg =
      css.getPropertyValue('--paper').trim() || css.getPropertyValue('--panel').trim() || '#162129'
    const horizontal = !!props.horizontal
    const category = {
      type: 'category' as const,
      data: props.dates,
      boundaryGap: horizontal || props.series.some((s) => s.kind === 'bar' || s.kind === 'candle'),
      axisLabel: {
        color: ink,
        hideOverlap: true,
        width: horizontal ? 155 : 90,
        overflow: 'truncate' as const,
      },
      axisLine: { lineStyle: { color: grid } },
      axisTick: { show: false },
    }
    const value = {
      type: scale.value,
      min: props.bounds?.[0],
      max: props.bounds?.[1],
      scale:
        !props.bounds &&
        props.baseline === undefined &&
        !props.series.some((s) => s.kind === 'bar'),
      name: props.unit,
      nameTextStyle: { color: ink },
      axisLabel: { color: ink, formatter: (v: number) => valueText(v) },
      splitLine: { lineStyle: { color: grid, opacity: 0.6 } },
    }
    const series = props.series.map((s, i) => {
      const color = s.color ?? props.palette?.[i] ?? chartColor(s.name, i)
      const base = { id: s.name, name: s.name, itemStyle: { color } }
      const baseline =
        i === 0 && props.baseline !== undefined
          ? {
              silent: true,
              symbol: 'none' as const,
              label: { show: false },
              data: [{ [horizontal ? 'xAxis' : 'yAxis']: props.baseline }],
            }
          : undefined
      if (s.kind === 'candle')
        return {
          ...base,
          type: 'candlestick' as const,
          data: props.dates.map((_, j) => s.candles?.[j] ?? '-'),
          itemStyle: {
            color: '#16A085',
            color0: '#D65C67',
            borderColor: '#16A085',
            borderColor0: '#D65C67',
          },
          markLine: props.cutoff
            ? {
                silent: true,
                symbol: 'none' as const,
                label: { formatter: 'Cutoff', color: ink },
                data: [{ xAxis: props.cutoff }],
              }
            : undefined,
        }
      const data = props.dates.map((_, j) => finite(s.values[j]))
      if (s.kind === 'bar')
        return {
          ...base,
          type: 'bar' as const,
          data,
          barMaxWidth: horizontal ? 22 : 14,
          markLine: baseline,
        }
      const markers = s.markers ?? (i === 0 ? props.markers : undefined) ?? []
      return {
        ...base,
        type: 'line' as const,
        data,
        connectNulls: false,
        smooth: false,
        step: s.kind === 'step' ? ('end' as const) : (false as const),
        showSymbol: s.kind === 'point' || data.filter((v) => v !== null).length === 1,
        symbol: s.kind === 'point' ? 'diamond' : 'circle',
        symbolSize: s.kind === 'point' ? 8 : 5,
        lineStyle: {
          width: s.kind === 'point' ? 0 : 2,
          color,
          type:
            s.dashed || /passif|benchmark/i.test(s.name) ? ('dashed' as const) : ('solid' as const),
        },
        markLine:
          props.cutoff && i === 0
            ? {
                silent: true,
                symbol: 'none' as const,
                label: { formatter: 'Cutoff', color: ink },
                data: [{ xAxis: props.cutoff }],
                lineStyle: { type: 'dashed' as const, color: ink },
              }
            : baseline,
        markPoint: markers.length
          ? {
              symbol: 'circle',
              symbolSize: 8,
              label: { show: false },
              data: markers
                .filter((j) => j >= 0 && j < data.length && data[j] !== null)
                .map((j) => ({ coord: [props.dates[j], data[j]] })),
            }
          : undefined,
      }
    })
    const options: EChartsOption = {
      textStyle: { color: ink, fontFamily: 'system-ui, sans-serif' },
      animation: false,
      aria: { enabled: true },
      grid: {
        left: horizontal ? 165 : 78,
        right: 24,
        bottom: horizontal ? 34 : 58,
        top: 42,
        containLabel: false,
      },
      legend: { top: 0, type: 'scroll', textStyle: { color: ink }, pageTextStyle: { color: ink } },
      tooltip: {
        trigger: 'axis',
        confine: true,
        renderMode: 'richText',
        backgroundColor: bg,
        borderColor: grid,
        textStyle: { color: ink },
        axisPointer: { type: horizontal ? 'shadow' : 'cross' },
        valueFormatter: (v) =>
          Array.isArray(v) ? v.map((n) => valueText(n)).join(' / ') : valueText(v),
      },
      xAxis: horizontal ? value : category,
      yAxis: horizontal ? { ...category, inverse: true } : value,
      dataZoom: horizontal
        ? []
        : [
            {
              id: 'inside',
              type: 'inside',
              xAxisIndex: 0,
              filterMode: 'none',
              zoomOnMouseWheel: 'ctrl',
            },
            {
              id: 'navigator',
              type: 'slider',
              xAxisIndex: 0,
              filterMode: 'none',
              height: 17,
              bottom: 6,
              borderColor: grid,
              textStyle: { color: ink },
              showDataShadow: false,
            },
          ],
      series: series as EChartsOption['series'],
    }
    const dateSet = props.dates[0] ?? ''
    const reset =
      horizontal !== lastHorizontal || scale.value !== lastScale || dateSet !== lastDateSet
    chart.setOption(options, reset ? { notMerge: true } : { replaceMerge: ['series'] })
    lastHorizontal = horizontal
    lastScale = scale.value
    lastDateSet = dateSet
    syncGroup()
    error.value = ''
  } catch (e) {
    error.value = String(e)
  }
}
function choose(index: number) {
  if (!props.dates.length) return
  selected.value = Math.max(0, Math.min(props.dates.length - 1, index))
  chart?.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: selected.value })
  emit('select', props.dates[selected.value])
}
function range(count: number) {
  if (!chart || props.horizontal) return
  const end = props.dates.length - 1
  if (end < 0) return
  chart.dispatchAction({
    type: 'dataZoom',
    startValue: Math.max(0, end - count + 1),
    endValue: end,
  })
}
function csv() {
  saveBlob(
    new Blob([makeCsv(props.dates, props.series)], { type: 'text/csv;charset=utf-8' }),
    'marketgpt-chart.csv',
  )
}
function png() {
  if (!chart) return
  const a = document.createElement('a')
  a.download = 'marketgpt-chart.png'
  a.href = chart.getDataURL({
    type: 'png',
    pixelRatio: 2,
    backgroundColor: getComputedStyle(frame.value!).backgroundColor,
  })
  a.click()
}
async function expand() {
  expanded.value = !expanded.value
  await nextTick()
  chart?.resize()
}
function mount() {
  if (!host.value || chart) return
  try {
    chart = init(host.value)
    chart.on('click', (p) => {
      if (typeof p.dataIndex === 'number') choose(p.dataIndex)
    })
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(host.value)
    draw()
  } catch (e) {
    error.value = String(e)
  }
}
onMounted(mount)
watch(
  () => [
    props.dates,
    props.series,
    props.markers,
    props.unit,
    props.palette,
    props.bounds,
    props.baseline,
    props.horizontal,
    props.cutoff,
    props.group,
  ],
  () => {
    if (!canLog.value) scale.value = 'value'
    selected.value = Math.min(selected.value, Math.max(0, props.dates.length - 1))
    draw()
    void nextTick(() => chart?.resize())
  },
  { deep: true },
)
watch(scale, draw)
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = undefined
})
</script>

<template>
  <div
    ref="frame"
    class="chart-frame"
    :class="{
      'chart-expanded': expanded,
      'chart-compact': compact,
      'chart-horizontal': horizontal,
      'chart-presentation': presentation,
    }"
  >
    <div v-if="!presentation" class="chart-tools" aria-label="Contrôles du graphique">
      <template v-if="!horizontal">
        <button type="button" @click="range(20)">20 s.</button>
        <button type="button" @click="range(60)">60 s.</button>
        <button type="button" @click="range(120)">120 s.</button>
        <button type="button" @click="range(dates.length)">Tout</button>
        <button
          v-if="canLog"
          type="button"
          :aria-pressed="scale === 'log'"
          @click="scale = scale === 'log' ? 'value' : 'log'"
        >
          Log
        </button>
      </template>
      <button type="button" :aria-expanded="expanded" @click="expand">
        {{ expanded ? 'Réduire' : 'Agrandir' }}
      </button>
      <button type="button" :disabled="!valid" @click="png">PNG</button>
      <button type="button" :disabled="!valid" @click="csv">CSV</button>
    </div>
    <p v-if="error" role="alert">Graphique indisponible : {{ error }}</p>
    <p v-if="!valid">Aucune observation disponible.</p>
    <div
      v-show="valid"
      ref="host"
      class="research-chart chart-canvas"
      role="img"
      :aria-label="label"
    />
    <div v-if="valid && !horizontal && !presentation && dates.length > 1" class="chart-session">
      <label
        >Séance
        <input
          :value="selected"
          type="range"
          min="0"
          :max="dates.length - 1"
          @input="choose(Number(($event.target as HTMLInputElement).value))"
      /></label>
      <output>{{ dates[selected] }}</output>
      <span v-for="s in series" :key="s.name"
        >{{ s.name }} : {{ valueText(s.values[selected]) }}</span
      >
    </div>
    <details v-if="valid && !presentation">
      <summary>Données du graphique</summary>
      <div class="chart-data-table">
        <table>
          <caption>
            {{
              label
            }}
            ·
            {{
              unit
            }}
          </caption>
          <thead>
            <tr>
              <th scope="col">Observation</th>
              <th v-for="s in series" :key="s.name" scope="col">{{ s.name }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(date, i) in dates" :key="i">
              <th scope="row">{{ date }}</th>
              <td v-for="s in series" :key="s.name">
                {{
                  s.kind === 'candle' && s.candles?.[i]
                    ? s.candles[i]?.map(valueText).join(' / ')
                    : valueText(s.values[i])
                }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </div>
</template>
<style scoped>
.chart-frame {
  min-width: 0;
  color: inherit;
  background: var(--paper, var(--panel, transparent));
  font-variant-numeric: tabular-nums;
}
.chart-tools,
.chart-session {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  align-items: center;
  padding: 5px 0;
  font-size: 12px;
}
.chart-tools button {
  font: inherit;
  padding: 5px 9px;
  color: inherit;
  border: 1px solid var(--line, var(--border, #8190a3));
  background: transparent;
  border-radius: 5px;
  cursor: pointer;
}
.chart-tools button:disabled {
  opacity: 0.5;
  cursor: default;
}
.chart-tools button[aria-pressed='true'] {
  border-color: #5285df;
}
.chart-canvas {
  width: 100%;
  height: 350px;
  min-height: 200px;
}
.chart-compact .chart-canvas {
  height: 240px;
}
.chart-horizontal .chart-canvas {
  height: 400px;
}
.chart-expanded .chart-canvas {
  height: min(74vh, 760px) !important;
}
.chart-presentation .chart-canvas {
  height: max(360px, 42vh) !important;
}
.chart-session input {
  max-width: 110px;
  vertical-align: middle;
}
.chart-data-table {
  max-height: 250px;
  overflow: auto;
}
.chart-data-table table {
  width: 100%;
  border-collapse: collapse;
}
.chart-data-table th,
.chart-data-table td {
  padding: 5px;
  text-align: left;
  white-space: nowrap;
}
@media (max-width: 600px) {
  .chart-canvas {
    height: 260px;
  }
  .chart-horizontal .chart-canvas {
    height: 400px;
  }
}
</style>
