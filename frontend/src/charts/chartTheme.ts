/**
 * Shared ECharts visual configuration for R1 and R2 dashboard charts.
 *
 * R2 radar charts and scenario/parameter comparison charts should import these
 * tokens to maintain consistent 0-1 scales, palette hierarchy, and tooltip
 * formatting. Missing, not_applicable, failed, or not_run metrics must never
 * be coerced to 0 in chart series.
 */

export const CHART_COLORS = {
  recall: '#0d6b70',
  precision: '#2563eb',
  faithfulness: '#7c3aed',
  relevancy: '#0891b2',
  baseline: '#64748b',
  zero: '#d97706',
  track: '#f1f5f9',
  ink: '#0f172a',
  label: '#334155',
  axis: '#64748b',
  splitLine: '#e2e8f0',
  tooltipBg: '#ffffff',
  tooltipBorder: '#cbd5e1',
} as const

export const CHART_FONT_FAMILY =
  "'Inter', 'PingFang SC', 'Microsoft YaHei UI', 'Microsoft YaHei', 'Noto Sans SC', sans-serif"

export const CHART_MONO_FAMILY =
  "'JetBrains Mono', ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', monospace"

export function formatChartScore(value: unknown): string {
  if (value == null || value === '') return '—'
  const num = Number(value)
  return Number.isFinite(num) ? num.toFixed(3) : '—'
}

export const CHART_TOOLTIP_BASE = {
  backgroundColor: CHART_COLORS.tooltipBg,
  borderColor: CHART_COLORS.tooltipBorder,
  borderWidth: 1,
  padding: [8, 12] as [number, number],
  textStyle: {
    color: CHART_COLORS.ink,
    fontSize: 12,
    fontFamily: CHART_FONT_FAMILY,
  },
  extraCssText: 'border-radius: 8px; box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);',
}

export const CHART_SCORE_AXIS_BASE = {
  type: 'value' as const,
  min: 0,
  max: 1,
  interval: 0.2,
  axisLabel: {
    color: CHART_COLORS.axis,
    fontSize: 11,
    fontFamily: CHART_MONO_FAMILY,
    formatter: (value: number) => value.toFixed(1),
  },
  splitLine: {
    lineStyle: {
      color: CHART_COLORS.splitLine,
      type: 'dashed' as const,
    },
  },
  axisLine: { show: false },
  axisTick: { show: false },
}
