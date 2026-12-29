<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use, type ECharts } from 'echarts/core'
import { RadarChart, BarChart } from 'echarts/charts'
import { RadarComponent, GridComponent, TooltipComponent, GraphicComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EvaluationCase, MetricSummary } from '@/domain/types'
import { scenarioGroup, summarizeCases } from '@/domain/summarize'
import { scenarioLabel } from '@/domain/metrics'
import { CHART_COLORS as colors, CHART_FONT_FAMILY, CHART_SCORE_AXIS_BASE, CHART_TOOLTIP_BASE,
  formatChartScore as format } from './chartTheme'

use([RadarChart, BarChart, RadarComponent, GridComponent, TooltipComponent, GraphicComponent, CanvasRenderer])
const props = defineProps<{ metrics: MetricSummary[]; cases: EvaluationCase[]; k: number; selected: string }>()
const emit = defineEmits<{ select: [scenario: string] }>()
const keys = ['single_hop', 'multi_hop', 'refusal', 'coreference']
const palette = [colors.recall, colors.precision, colors.faithfulness, colors.relevancy]
const groups = computed(() => keys.map(key => {
  const rows = props.cases.filter(item => scenarioGroup(item.scenario) === key)
  return { key, label: scenarioLabel(key), total: rows.length, metrics: summarizeCases(rows, props.k).metrics }
}))
function choose(index: number) {
  const group = groups.value[index]
  if (group?.total) emit('select', group.key === props.selected ? 'all' : group.key)
}

const radarEl = ref<HTMLElement>()
const barsEl = ref<HTMLElement>()
let radar: ECharts | undefined
let bars: ECharts | undefined
let observer: ResizeObserver | undefined

function draw() {
  if (!radar || !bars) return
  const values = props.metrics.map(m => m.average)
  const complete = !values.includes(null)
  const radius = Math.min(94, radar.getWidth() / 2 - 89)
  const cx = radar.getWidth() / 2
  const cy = radar.getHeight() / 2
  // ECharts closes a radar polygon through its centre for missing coordinates.
  // Only draw isolated valid points when the four axes are incomplete.
  radar.setOption({
    animation: false,
    radar: {
      radius: Math.max(35, radius), splitNumber: 5, nameGap: 9,
      axisName: { color: colors.label, fontFamily: CHART_FONT_FAMILY, fontSize: 11, lineHeight: 16 },
      splitArea: { areaStyle: { color: ['#fff', colors.track] } },
      splitLine: { lineStyle: { color: colors.splitLine } },
      indicator: props.metrics.map(m => ({
        name: m.label + '\n' + format(m.average) + ' · ' + m.validCount + '题', min: 0, max: 1,
      })),
    },
    series: [{
      type: 'radar', symbolSize: 7, color: colors.recall, areaStyle: { opacity: 0.16 },
      data: complete ? [{ value: values }] : [],
    }],
    graphic: complete ? [] : values.flatMap((v, i) => {
      if (v == null) return []
      const distance = v * Math.max(35, radius)
      return [{ type: 'circle', shape: {
        cx: cx - Math.sin(i * Math.PI / 2) * distance,
        cy: cy - Math.cos(i * Math.PI / 2) * distance, r: 4,
      }, style: { fill: palette[i] }, z: 5 }]
    }),
  }, true)
  bars.setOption({
    animation: false,
    grid: { left: 37, right: 8, bottom: 12, top: 18 },
    tooltip: {
      ...CHART_TOOLTIP_BASE, trigger: 'axis', confine: true,
      formatter: (points: { dataIndex: number }[]) => {
        const group = groups.value[points[0]?.dataIndex]
        if (!group) return ''
        return [group.label, ...group.metrics.map(m =>
          m.label + '　' + format(m.average) + ' · 有效 ' + m.validCount + ' 题')].join('<br>')
      },
    },
    xAxis: { type: 'category', data: groups.value.map(g => g.label), show: false },
    yAxis: CHART_SCORE_AXIS_BASE,
    series: props.metrics.map((m, i) => ({
      type: 'bar', name: m.label, barMaxWidth: 22, barGap: '20%', showBackground: true,
      backgroundStyle: { color: colors.track, borderRadius: [3,3,0,0] },
      itemStyle: { color: palette[i], borderRadius: [3,3,0,0] },
      data: groups.value.map(g => g.metrics[i].average),
      label: { show: true, position: 'top', fontSize: 10, color: colors.zero,
        formatter: (p: { value: unknown }) => p.value === 0 ? '0' : '' },
    })),
  }, true)
}
onMounted(() => {
  const a = radarEl.value!, b = barsEl.value!
  observer = new ResizeObserver(() => {
    if (!a.clientWidth || !b.clientWidth) return
    if (!bars) {
      radar = init(a)
      bars = init(b)
      bars.getZr().on('click', e => {
        const point = [e.offsetX, e.offsetY]
        if (bars?.containPixel({ gridIndex: 0 }, point)) {
          choose(Number(bars.convertFromPixel({ xAxisIndex: 0 }, e.offsetX)))
        }
      })
    }
    radar?.resize()
    bars.resize()
    draw()
  })
  observer.observe(a)
  observer.observe(b)
})
watch(() => [props.metrics, groups.value], draw, { flush: 'post' })
onBeforeUnmount(() => {
  observer?.disconnect()
  radar?.dispose()
  bars?.dispose()
})
</script>

<template>
  <div id="comparison" class="comparison">
    <section class="card">
      <header><h2>四项指标雷达图</h2><span>0–1　·　无基线</span></header>
      <div ref="radarEl" class="radar" role="img"
        :aria-label="metrics.map(m => m.label + ' ' + m.valueLabel + ' 有效 ' + m.validCount + ' 题').join('，')" />
      <p>{{ metrics.every(m => m.average !== null) ? '各轴标注均值与有效题数' : '无有效题的轴显示 —，仅标出有效分值' }}</p>
    </section>
    <section class="card">
      <header><h2>四类场景对比</h2><span>点击分组筛选 · 再次点击取消</span></header>
      <div class="legend">
        <span v-for="(m, i) in metrics" :key="m.key"><i :style="{ background: palette[i] }" />{{ m.label }}</span>
      </div>
      <div ref="barsEl" class="bars" role="img" aria-label="场景分组柱状图，浅灰为刻度背景" />
      <div class="group-links">
        <button v-for="(g,i) in groups" :key="g.key" type="button" :disabled="!g.total"
          :aria-pressed="g.key === selected" @click="choose(i)">
          {{ g.label }} · {{ g.total }} 题
          <span class="sr-only">{{ g.metrics.map(m => m.label + ' ' + m.valueLabel + ' 有效 ' + m.validCount + ' 题').join('，') }}</span>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.comparison { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.32fr); gap:14px; scroll-margin-top:80px }
section { padding:18px 20px; min-width:0 }
header, .legend { display:flex; align-items:center; gap:10px; flex-wrap:wrap; font-size:12px; color:var(--subtle) }
header { justify-content:space-between }
h2 { margin:0; font-size:16px; color:var(--ink) }
.radar { height:280px }
.bars { height:210px }
p { margin:0; text-align:center; font-size:12px; color:var(--muted) }
.legend { margin-top:16px; gap:6px 16px; color:var(--ink-soft) }
i { display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:5px }
.group-links { display:grid; grid-template-columns:repeat(4,1fr); margin:0 8px 0 37px }
button { color:var(--ink-soft); font-size:12px; border:0; border-radius:6px; background:none; padding:6px 1px }
button:hover:enabled, button[aria-pressed=true] { background:var(--brand-soft); color:var(--brand-dark) }
button:disabled { color:var(--subtle); cursor:default }
@media (max-width: 940px) { .comparison { grid-template-columns: minmax(0,1fr) } }
@media (max-width: 480px) { section { padding:12px 6px } .radar { height:230px } }
</style>
