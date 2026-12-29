<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use } from 'echarts/core'
import type { ECharts } from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import EmptyState from '@/components/EmptyState.vue'

use([BarChart, GridComponent, TooltipComponent, CanvasRenderer])

interface ChartPoint {
  key: string
  label: string
  value: number
  color: string
}

const props = defineProps<{
  points: ChartPoint[]
}>()

const chartEl = ref<HTMLDivElement | null>(null)
let chart: ECharts | null = null
let resizeHandler: (() => void) | null = null

function render(): void {
  if (!props.points.length || !chartEl.value) return
  if (!chart) chart = init(chartEl.value)
  chart.setOption(
    {
      animation: false,
      grid: { left: 94, right: 24, top: 10, bottom: 34 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        valueFormatter: (value: unknown) => `${Number(value).toFixed(3)}`,
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 1,
        interval: 0.2,
        axisLabel: { color: '#667085', fontSize: 11, formatter: (value: number) => value.toFixed(1) },
        splitLine: { lineStyle: { color: '#eef2f7', type: 'dashed' } },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: props.points.map((point) => point.label),
        axisLabel: { color: '#344054', fontSize: 12, fontWeight: 600 },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          barWidth: 22,
          data: props.points.map((point) => ({
            value: point.value,
            itemStyle: { color: point.color, borderRadius: [0, 5, 5, 0] },
          })),
          label: {
            show: true,
            position: 'right',
            formatter: (params: { value?: unknown }) => Number(params.value).toFixed(3),
            color: '#344054',
            fontSize: 12,
            fontWeight: 700,
          },
        },
      ],
    },
    true,
  )
  chart.resize()
}

function handleResize(): void {
  chart?.resize()
}

onMounted(async () => {
  await nextTick()
  render()
  resizeHandler = handleResize
  window.addEventListener('resize', resizeHandler)
})

watch(
  () => props.points,
  async () => {
    await nextTick()
    render()
  },
  { deep: true },
)

onBeforeUnmount(() => {
  if (resizeHandler) window.removeEventListener('resize', resizeHandler)
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div v-if="points.length" ref="chartEl" class="bar-chart" role="img" aria-label="有效检索指标均值柱状图" />
  <EmptyState
    v-else
    compact
    title="无数据"
    description="当前筛选没有有效检索题，缺失或不适用不会被画成 0 分。"
  />
</template>

<style scoped>
.bar-chart {
  width: 100%;
  height: 236px;
}
</style>
