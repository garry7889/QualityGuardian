import type {
  BatchSummary,
  CaseFilters,
  EvaluationCase,
  MetricGroup,
  MetricKey,
  MetricSummary,
  MetricValue,
} from './types'
import { metricLabel } from './metrics'

export function metricValueFor(caseItem: EvaluationCase, key: MetricKey): MetricValue {
  if (key === 'recallAtK') return caseItem.retrieval.recallAtK
  if (key === 'precisionAtK') return caseItem.retrieval.precisionAtK
  if (key === 'faithfulness') return caseItem.generation.faithfulness
  return caseItem.generation.relevancy
}

function mean(values: number[]): number | null {
  if (values.length === 0) return null
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

function summarizeMetric(
  key: MetricKey,
  group: MetricGroup,
  cases: EvaluationCase[],
  k: number,
): MetricSummary {
  const values = cases.map((item) => metricValueFor(item, key))
  const validValues = values
    .filter((value) => value.status === 'valid' && value.value !== null)
    .map((value) => value.value as number)
  const average = mean(validValues)
  const counts = {
    validCount: values.filter((value) => value.status === 'valid').length,
    zeroCount: values.filter((value) => value.status === 'valid' && value.value === 0).length,
    notApplicableCount: values.filter((value) => value.status === 'not_applicable').length,
    missingCount: values.filter((value) => value.status === 'missing').length,
    scoringFailedCount: values.filter((value) => value.status === 'scoring_failed').length,
    notRunCount: values.filter((value) => value.status === 'not_run').length,
    pendingContextCount: values.filter(
      (value) => value.transition === 'context_missing',
    ).length,
    totalCount: values.length,
  }

  let valueLabel = '无数据'
  let meanKind: MetricSummary['meanKind'] = 'no_data'
  if (average !== null) {
    valueLabel = average.toFixed(3)
    meanKind = 'value'
  } else if (group === 'retrieval') {
    // 检索指标没有有效题时统一显示“无数据”，不能渲染成 0。
    valueLabel = '无数据'
    meanKind = 'no_data'
  } else if (counts.totalCount > 0 && counts.pendingContextCount === counts.totalCount) {
    valueLabel = '待补充上下文'
    meanKind = 'pending_context'
  } else if (counts.totalCount > 0 && counts.notRunCount === counts.totalCount) {
    valueLabel = '未评分'
    meanKind = 'not_run'
  } else if (counts.totalCount > 0 && counts.notApplicableCount === counts.totalCount) {
    valueLabel = '不适用'
    meanKind = 'not_applicable'
  } else if (counts.totalCount > 0 && counts.missingCount === counts.totalCount) {
    valueLabel = '数据缺失'
    meanKind = 'missing'
  } else if (counts.totalCount > 0 && counts.scoringFailedCount === counts.totalCount) {
    valueLabel = '评分失败'
    meanKind = 'scoring_failed'
  }

  return {
    key,
    label: metricLabel(key, k),
    group,
    average,
    valueLabel,
    meanKind,
    ...counts,
  }
}

export function isRefusalMismatch(item: EvaluationCase): boolean {
  return (
    (item.state === 'answered' || item.state === 'refused') &&
    item.expectedRefusal !== null &&
    item.expectedRefusal !== item.actualRefusal
  )
}

export function summarizeCases(cases: EvaluationCase[], k = 3): BatchSummary {
  const included = cases.filter((item) => item.includeInSingleTurnSummary)
  const excluded = cases.length - included.length
  const expectedRefusal = included.filter((item) => item.expectedRefusal === true).length
  const actualRefusal = included.filter((item) => item.actualRefusal).length
  const refusalMismatch = included.filter(isRefusalMismatch).length
  const pendingContext = included.filter((item) => item.flags.pendingContext).length
  const dataAnomalies = included.filter((item) => item.dataWarning !== null).length
  const retrievalKeys: MetricKey[] = ['recallAtK', 'precisionAtK']
  const generationKeys: MetricKey[] = ['faithfulness', 'relevancy']

  const metrics = [
    ...retrievalKeys.map((key) => summarizeMetric(key, 'retrieval', included, k)),
    ...generationKeys.map((key) => summarizeMetric(key, 'generation', included, k)),
  ]
  const byKey = Object.fromEntries(metrics.map((item) => [item.key, item])) as Record<
    MetricKey,
    MetricSummary
  >
  const validCaseCount = included.filter(
    (item) =>
      item.retrieval.recallAtK.status === 'valid' &&
      item.retrieval.precisionAtK.status === 'valid',
  ).length

  return {
    totalCases: cases.length,
    includedCases: included.length,
    excludedCases: excluded,
    expectedRefusalCases: expectedRefusal,
    actualRefusalCases: actualRefusal,
    refusedCases: actualRefusal,
    refusalMismatchCases: refusalMismatch,
    pendingContextCases: pendingContext,
    dataAnomalyCases: dataAnomalies,
    metrics,
    retrieval: {
      recallAtK: byKey.recallAtK,
      precisionAtK: byKey.precisionAtK,
      validCaseCount,
      hasValid: byKey.recallAtK.average !== null || byKey.precisionAtK.average !== null,
    },
    generation: {
      faithfulness: byKey.faithfulness,
      relevancy: byKey.relevancy,
    },
  }
}

export function scenarioGroup(value: string): string {
  return ['positive', 'direct'].includes(value) ? 'single_hop' : value
}

export function caseMatchesFilters(item: EvaluationCase, filters: CaseFilters): boolean {
  if (filters.scenario && filters.scenario !== 'all' && scenarioGroup(item.scenario) !== scenarioGroup(filters.scenario)) {
    return false
  }
  if (filters.status && filters.status !== 'all' && item.state !== filters.status) {
    return false
  }
  if (filters.refusal && filters.refusal !== 'all') {
    if (filters.refusal === 'expected' && item.expectedRefusal !== true) return false
    if (filters.refusal === 'actual' && !item.actualRefusal) return false
    if (filters.refusal === 'mismatch' && !isRefusalMismatch(item)) return false
  }
  if (filters.context && filters.context !== 'all') {
    if (filters.context === 'pending' && !item.flags.pendingContext) return false
  }
  if (filters.quality === 'failed' && item.state !== 'error' && !item.flags.scoringFailed) return false
  if (filters.quality === 'low') {
    const metrics = [...Object.values(item.retrieval), ...Object.values(item.generation)]
    if (!item.includeInSingleTurnSummary || !metrics.some(
      m => m.status === 'valid' && m.value !== null && m.value < 0.5,
    )) return false
  }
  const query = filters.query.trim().toLowerCase()
  if (!query) return true
  return [item.caseId, item.question, item.groundTruth]
    .join(' ')
    .toLowerCase()
    .includes(query)
}

export function filterCases(cases: EvaluationCase[], filters: CaseFilters): EvaluationCase[] {
  return cases.filter((item) => caseMatchesFilters(item, filters))
}

export function countUnscoredMetrics(summary: BatchSummary): number {
  return summary.generation.faithfulness.notRunCount + summary.generation.relevancy.notRunCount
}

export function metricSummaryByKey(
  summary: BatchSummary,
  key: MetricKey,
): MetricSummary | undefined {
  return summary.metrics.find((item) => item.key === key)
}
