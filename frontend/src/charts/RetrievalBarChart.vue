<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use } from 'echarts/core'
import type { ECharts } from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import EmptyState from '@/components/EmptyState.vue'
import {
  CHART_COLORS,
  CHART_FONT_FAMILY,
  CHART_MONO_FAMILY,
  CHART_SCORE_AXIS_BASE,
  CHART_TOOLTIP_BASE,
  formatChartScore,
} from './chartTheme'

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
let resizeObserver: ResizeObserver | null = null

function render(): void {
  if (!props.points.length || !chartEl.value) {
    if (chart) {
      chart.dispose()
      chart = null
    }
    return
  }
  if (!chart) chart = init(chartEl.value)
  chart.setOption(
    {
      animation: false,
      grid: { left: 96, right: 56, top: 14, bottom: 28 },
      tooltip: {
        ...CHART_TOOLTIP_BASE,
        trigger: 'axis',
        axisPointer: {
          type: 'shadow',
          shadowStyle: { color: 'rgba(13, 107, 112, 0.05)' },
        },
        valueFormatter: (value: unknown) => {
          const num = Number(value)
          return Number.isFinite(num)
            ? `${num.toFixed(3)}（${(num * 100).toFixed(1)}%）`
            : '—'
        },
      },
      xAxis: {
        ...CHART_SCORE_AXIS_BASE,
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: props.points.map((point) => point.label),
        axisLabel: {
          color: CHART_COLORS.label,
          fontSize: 12,
          fontWeight: 600,
          fontFamily: CHART_FONT_FAMILY,
          margin: 12,
        },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          barWidth: 26,
          showBackground: true,
          backgroundStyle: {
            color: CHART_COLORS.track,
            borderRadius: [0, 6, 6, 0],
          },
          data: props.points.map((point) => ({
            value: point.value,
            itemStyle: {
              color: point.value === 0 ? CHART_COLORS.zero : point.color,
              borderRadius: [0, 6, 6, 0],
            },
          })),
          label: {
            show: true,
            position: 'right',
            distance: 8,
            formatter: (params: { value?: unknown }) => formatChartScore(params.value),
            color: CHART_COLORS.ink,
            fontSize: 12,
            fontWeight: 700,
            fontFamily: CHART_MONO_FAMILY,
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
  if (typeof ResizeObserver !== 'undefined' && chartEl.value) {
    resizeObserver = new ResizeObserver(() => handleResize())
    resizeObserver.observe(chartEl.value)
  }
})

watch(
  () => props.points,
  async () => {
    await nextTick()
    render()
    if (resizeObserver && chartEl.value) {
      resizeObserver.disconnect()
      resizeObserver.observe(chartEl.value)
    }
  },
  { deep: true },
)

onBeforeUnmount(() => {
  if (resizeHandler) window.removeEventListener('resize', resizeHandler)
  resizeObserver?.disconnect()
  resizeObserver = null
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
  min-height: 196px;
  height: 100%;
}
</style>
