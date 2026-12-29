import type {
  CaseState,
  MetricGroup,
  MetricKey,
  MetricStatus,
  MetricTransition,
  MetricValue,
} from './types'

export interface MetricDefinition {
  key: MetricKey
  label: string
  group: MetricGroup
}

export const METRIC_DEFINITIONS: MetricDefinition[] = [
  { key: 'recallAtK', label: 'Recall@k', group: 'retrieval' },
  { key: 'precisionAtK', label: 'Precision@k', group: 'retrieval' },
  { key: 'faithfulness', label: 'Faithfulness', group: 'generation' },
  { key: 'relevancy', label: 'Relevancy', group: 'generation' },
]

export const METRIC_STATUS_LABELS: Record<MetricStatus, string> = {
  valid: '有效',
  not_applicable: '不适用',
  missing: '数据缺失',
  scoring_failed: '评分失败',
  not_run: '未评分',
}

export const CASE_STATE_LABELS: Record<CaseState, string> = {
  answered: '已回答',
  refused: '已拒答',
  error: '执行失败',
  unsupported_multi_turn: '当前接口暂不支持多轮',
}

export function metricLabel(key: MetricKey, k: number): string {
  if (key === 'recallAtK') return `Recall@${k}`
  if (key === 'precisionAtK') return `Precision@${k}`
  return METRIC_DEFINITIONS.find((item) => item.key === key)?.label ?? key
}

export function metricStatusLabel(value: MetricValue): string {
  if (value.status === 'valid') {
    return value.value === 0 ? '有效零分' : '有效'
  }
  if (value.status === 'not_run' && value.transition === 'context_missing') {
    return '待补充上下文'
  }
  if (value.status === 'not_applicable' && value.transition === 'multi_turn_unsupported') {
    return '当前接口暂不支持多轮'
  }
  return METRIC_STATUS_LABELS[value.status]
}

export function caseStateTone(state: CaseState): string {
  return {
    answered: 'status-valid',
    refused: 'status-not-applicable',
    error: 'status-scoring-failed',
    unsupported_multi_turn: 'status-unsupported',
  }[state]
}

export function dataWarningLabel(code: string): string {
  return (
    {
      refusal_with_references: '数据异常：预期拒答但存在参考块',
      answerable_without_references: '数据异常：可答题缺少参考块',
      missing_scenario: '数据异常：缺少预期回答意图',
    }[code] ?? `数据异常：${code}`
  )
}

export function metricStatusClass(value: MetricValue): string {
  if (value.status === 'valid') {
    return value.value === 0 ? 'status-zero' : 'status-valid'
  }
  if (value.status === 'not_run' && value.transition === 'context_missing') {
    return 'status-pending'
  }
  if (value.status === 'not_applicable' && value.transition === 'multi_turn_unsupported') {
    return 'status-unsupported'
  }
  return `status-${value.status.replaceAll('_', '-')}`
}

export function transitionLabel(transition: MetricTransition): string {
  return transition === 'context_missing'
    ? '待补充上下文（忠实度暂不可评）'
    : '当前接口暂不支持多轮'
}

export function valueDisplay(value: MetricValue, digits = 3): string {
  if (value.status === 'valid' && value.value !== null) {
    return formatScore(value.value, digits)
  }
  if (value.status === 'not_run' && value.transition === 'context_missing') {
    return '待补充上下文'
  }
  return metricStatusLabel(value)
}

export function formatScore(value: number, digits = 3): string {
  return value.toFixed(digits)
}

export function formatFraction(numerator: number, denominator: number): string {
  if (denominator <= 0) return '—'
  if (numerator === 0) return `0/${denominator}`
  const divisor = gcd(Math.abs(numerator), Math.abs(denominator))
  return `${numerator / divisor}/${denominator / divisor}`
}

function gcd(a: number, b: number): number {
  let x = a
  let y = b
  while (y !== 0) {
    const remainder = x % y
    x = y
    y = remainder
  }
  return x || 1
}

export function scenarioLabel(scenario: string): string {
  return (
    {
      single_hop: '正向问答',
      positive: '正向问答',
      multi_hop: '多跳推理',
      boundary: '边界场景',
      refusal: '预期拒答',
      coreference: '指代消解',
    }[scenario] ?? scenario
  )
}

export function responseStatusLabel(status: string): string {
  return (
    {
      answered: '已回答',
      refused: '已拒答',
      error: '执行失败',
      unsupported_multi_turn: '当前接口暂不支持多轮',
    }[status] ?? status
  )
}
