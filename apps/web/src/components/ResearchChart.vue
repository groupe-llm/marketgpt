<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { init, use, type ECharts } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  LegendComponent,
  MarkPointComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([
  LineChart,
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  LegendComponent,
  MarkPointComponent,
  CanvasRenderer,
])
const props = defineProps<{
  dates: string[]
  series: { name: string; values: (number | null)[] }[]
  palette?: string[]
  unit?: string
  markers?: number[]
  label: string
}>()
const host = ref<HTMLElement>()
let chart: ECharts, observer: ResizeObserver
function draw() {
  if (!chart || !host.value) return
  const ink = getComputedStyle(host.value).getPropertyValue('--text-2').trim()
  chart.setOption(
    {
      color: props.palette ?? ['#4278e8', '#188862'],
      textStyle: { color: ink },
      animation: false,
      grid: { left: 65, right: 18, bottom: 72, top: 45 },
      legend: { top: 0, textStyle: { color: ink } },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross' },
        valueFormatter: (v: number) =>
          typeof v === 'number' ? v.toFixed(2) + ' ' + (props.unit ?? 'USD') : '—',
      },
      xAxis: { type: 'category', data: props.dates, boundaryGap: false, axisLabel: { color: ink } },
      yAxis: { type: 'value', scale: true, name: props.unit ?? 'USD', axisLabel: { color: ink } },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
      series: props.series.map((s, i) => ({
        name: s.name,
        type: 'line',
        data: s.values,
        showSymbol: i > 0 || s.values.length < 16,
        lineStyle: { width: 3, type: i ? 'dashed' : 'solid' },
        markPoint: i
          ? undefined
          : {
              symbol: 'circle',
              symbolSize: 9,
              label: { show: false },
              data: (props.markers ?? []).map((k) => ({
                coord: [props.dates[k], s.values[k]],
              })),
            },
      })),
    },
    true,
  )
}
onMounted(() => {
  chart = init(host.value!)
  draw()
  observer = new ResizeObserver(() => chart.resize())
  observer.observe(host.value!)
})
watch(() => [props.dates, props.series, props.markers, props.unit], draw, { deep: true })
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>
<template>
  <div ref="host" class="research-chart" role="img" :aria-label="label" />
</template>
