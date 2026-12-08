<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { EChartsOption } from 'echarts'
import { init, use, type ECharts } from 'echarts/core'
import { BarChart, HeatmapChart, LineChart } from 'echarts/charts'
import {
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  ToolboxComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([
  LineChart,
  BarChart,
  HeatmapChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  VisualMapComponent,
  MarkLineComponent,
  ToolboxComponent,
  CanvasRenderer,
])

const props = defineProps<{ option: EChartsOption; label: string }>()
const host = ref<HTMLElement>()
let chart: ECharts, observer: ResizeObserver
function draw() {
  if (!chart || !host.value) return
  const style = getComputedStyle(host.value)
  const ink = style.getPropertyValue('--text-2').trim()
  const paper = style.getPropertyValue('--paper').trim()
  chart.setOption(
    {
      ...props.option,
      textStyle: { color: ink },
      backgroundColor: paper,
      animation: false,
      toolbox: {
        right: 4,
        top: 0,
        iconStyle: { borderColor: ink },
        feature: {
          saveAsImage: {
            title: 'Exporter en PNG',
            name: props.label,
            pixelRatio: 2,
            backgroundColor: paper,
          },
        },
      },
    },
    true,
  )
}
onMounted(() => {
  chart = init(host.value!, 'dark')
  draw()
  observer = new ResizeObserver(() => chart.resize())
  observer.observe(host.value!)
})
watch(() => [props.option, props.label], draw)
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>
<template>
  <div ref="host" class="research-chart" role="img" :aria-label="label" />
</template>
