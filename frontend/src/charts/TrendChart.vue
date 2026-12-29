<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use, type ECharts } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { metrics, type trendPoint } from '@/domain/experiments'
import { CHART_COLORS as C, CHART_SCORE_AXIS_BASE, CHART_TOOLTIP_BASE, formatChartScore } from './chartTheme'

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = defineProps<{ points: ReturnType<typeof trendPoint>[]; active: number }>()
const emit = defineEmits<{ select: [index: number] }>()
const colors = [C.recall, C.precision, C.faithfulness, C.relevancy]
const host = ref<HTMLDivElement>()
let chart: ECharts | undefined
let observer: ResizeObserver | undefined
function render() {
  const { points, active } = props
  chart?.setOption({
    animation: false,
    grid: { left: 36, top: 16, bottom: 15, right: 14 },
    xAxis: { type: 'category', show: false, data: points.map(p => p.id) },
    yAxis: CHART_SCORE_AXIS_BASE,
    tooltip: {
      ...CHART_TOOLTIP_BASE, confine: true, trigger: 'axis', renderMode: 'richText',
      formatter(items: { dataIndex: number }[]) {
        const p = points[items[0]?.dataIndex]
        return p ? [p.id, ...p.metrics.map(m => m.label + '   ' + formatChartScore(m.average) +
          '   有效 ' + m.validCount + ' 题')].join('\n') : ''
      },
    },
    series: metrics.map((m, i) => ({
      type: 'line', name: m.label, connectNulls: false, showAllSymbol: true, symbol: 'circle',
      color: colors[i], lineStyle: { width: 2.5, type: i === 3 ? 'dashed' : 'solid' },
      data: points.map((p, j) => ({ value: p.metrics[i].average, symbolSize: active === j ? 11 : 7,
        itemStyle: { borderWidth: 1.5, borderColor: '#fff' } })),
    })),
  }, true)
}
onMounted(() => {
  observer = new ResizeObserver(() => {
    if (!host.value?.clientWidth) return
    if (!chart) {
      chart = init(host.value)
      chart.getZr().on('click', e => {
        const i = Number(chart?.convertFromPixel({ xAxisIndex: 0 }, e.offsetX))
        if (props.points[i]) emit('select', i)
      })
    }
    chart.resize()
    render()
  })
  observer.observe(host.value!)
})
watch(() => [props.points, props.active], render, { flush: 'post' })
onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
</script>

<template>
  <div class="series-labels">
    <span v-for="(metric, i) in metrics" :key="metric.key"><i :style="{ background: colors[i] }" />{{ metric.label }}</span>
  </div>
  <div class="trend-scroll">
    <div :style="{ minWidth: 50 + points.length * 88 + 'px' }">
      <div ref="host" class="trend-host" role="img" aria-label="四指标均值随运行顺序的变化，缺值处断开" />
      <div class="rounds">
        <button v-for="(p, i) in points" :key="p.id" type="button" :aria-pressed="i === active"
          :title="p.id" @click="emit('select', i)">
          第 {{ i+1 }} 轮
          <small>{{ p.metrics.map(m => m.validCount).join(' / ') }}</small>
        </button>
      </div>
    </div>
  </div>
</template>
<style scoped>
.series-labels { display:flex; flex-wrap:wrap; gap:6px 18px; font-size:12px; color:var(--muted); margin:14px 0 4px }
i { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:5px }
.trend-scroll { overflow-x:auto }
.trend-host { height:226px }
.rounds { display:flex; margin:0 14px 0 36px }
button { flex:1; padding:5px 0; border-radius:6px; border:0; background:none; color:var(--muted); font-size:12px }
button:hover,button[aria-pressed=true] { background:var(--brand-soft); color:var(--brand-dark); font-weight:650 }
small { display:block; font:11px var(--font-mono); margin-top:4px }
</style>
