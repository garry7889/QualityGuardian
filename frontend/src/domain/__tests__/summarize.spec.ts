import { scenarioLabel } from '@/domain/metrics'
import { describe, expect, it } from 'vitest'
import { sampleBatches } from '@/api/sampleData'
import { countUnscoredMetrics, filterCases, summarizeCases } from '@/domain/summarize'

function batch(batchId: string) {
  const found = sampleBatches.find((item) => item.batchId === batchId)
  if (!found) throw new Error(`missing batch ${batchId}`)
  return found
}

const all = { scenario: 'all', status: 'all', refusal: 'all', context: 'all', query: '' }

describe('R1 summary semantics', () => {
  it('computes Q1 retrieval means and keeps generation metrics unscored', () => {
    const q1 = batch('R1-Q1-001')
    const summary = summarizeCases(q1.cases, q1.k)

    expect(summary.retrieval.recallAtK.average).toBeCloseTo(0.5, 10)
    expect(summary.retrieval.precisionAtK.average).toBeCloseTo(1 / 3, 10)
    expect(summary.retrieval.recallAtK.label).toBe('Recall@3')
    expect(summary.retrieval.precisionAtK.label).toBe('Precision@3')
    expect(summary.retrieval.recallAtK.validCount).toBe(1)
    expect(summary.retrieval.precisionAtK.validCount).toBe(1)
    expect(summary.retrieval.validCaseCount).toBe(1)
    expect(summary.generation.faithfulness.average).toBeNull()
    expect(summary.generation.faithfulness.valueLabel).toBe('未评分')
    expect(summary.generation.relevancy.valueLabel).toBe('未评分')
    expect(summary.generation.faithfulness.notRunCount).toBe(1)
    expect(summary.generation.relevancy.notRunCount).toBe(1)
    expect(summary.expectedRefusalCases).toBe(0)
    expect(summary.actualRefusalCases).toBe(0)
    expect(countUnscoredMetrics(summary)).toBe(2)
  })

  it('shows no data when there is no valid question', () => {
    const item = batch('R1-NO-VALID-001')
    const summary = summarizeCases(item.cases, item.k)

    expect(summary.retrieval.recallAtK.average).toBeNull()
    expect(summary.retrieval.recallAtK.valueLabel).toBe('无数据')
    expect(summary.retrieval.recallAtK.validCount).toBe(0)
    expect(summary.retrieval.recallAtK.notApplicableCount).toBe(1)
    expect(summary.retrieval.recallAtK.missingCount).toBe(1)
    expect(summary.retrieval.validCaseCount).toBe(0)
    expect(summary.retrieval.hasValid).toBe(false)
    expect(summary.retrieval.recallAtK.average).not.toBe(0)
    expect(summary.expectedRefusalCases).toBe(1)
    expect(summary.actualRefusalCases).toBe(1)
  })

  it('keeps a valid zero distinct from no data', () => {
    const item = batch('R1-ZERO-001')
    const summary = summarizeCases(item.cases, item.k)

    expect(summary.retrieval.recallAtK.average).toBe(0)
    expect(summary.retrieval.recallAtK.valueLabel).toBe('0.000')
    expect(summary.retrieval.recallAtK.validCount).toBe(1)
    expect(summary.retrieval.recallAtK.zeroCount).toBe(1)
    expect(summary.retrieval.precisionAtK.average).toBe(0)
    expect(summary.retrieval.recallAtK.meanKind).toBe('value')
  })

  it('counts five metric states, excludes unsupported multi-turn, and keeps error cases', () => {
    const item = batch('R1-STATES-001')
    const summary = summarizeCases(item.cases, item.k)

    expect(summary.includedCases).toBe(6)
    expect(summary.excludedCases).toBe(1)
    expect(summary.expectedRefusalCases).toBe(1)
    expect(summary.actualRefusalCases).toBe(1)
    expect(summary.refusedCases).toBe(1)
    expect(summary.refusalMismatchCases).toBe(0)
    expect(summary.pendingContextCases).toBe(2)
    expect(summary.dataAnomalyCases).toBe(0)
    expect(summary.retrieval.recallAtK.validCount).toBe(3)
    expect(summary.retrieval.recallAtK.zeroCount).toBe(1)
    expect(summary.retrieval.recallAtK.notApplicableCount).toBe(1)
    expect(summary.retrieval.recallAtK.missingCount).toBe(1)
    expect(summary.retrieval.recallAtK.scoringFailedCount).toBe(1)
    expect(summary.generation.faithfulness.notRunCount).toBe(5)
    expect(summary.generation.faithfulness.pendingContextCount).toBe(2)
    expect(summary.generation.faithfulness.scoringFailedCount).toBe(1)
    expect(summary.generation.relevancy.notRunCount).toBe(5)
    expect(summary.generation.relevancy.pendingContextCount).toBe(0)
    expect(summary.generation.relevancy.scoringFailedCount).toBe(1)
  })

  it('separates expected and actual refusal counts and filters them independently', () => {
    const item = batch('R1-REFUSAL-001')
    const summary = summarizeCases(item.cases, item.k)

    expect(summary.includedCases).toBe(4)
    expect(summary.expectedRefusalCases).toBe(2)
    expect(summary.actualRefusalCases).toBe(2)
    expect(summary.refusedCases).toBe(2)
    expect(summary.refusalMismatchCases).toBe(2)
    expect(summary.pendingContextCases).toBe(2)

    const expected = filterCases(item.cases, { ...all, refusal: 'expected' })
    const actual = filterCases(item.cases, { ...all, refusal: 'actual' })
    const mismatch = filterCases(item.cases, { ...all, refusal: 'mismatch' })
    const pending = filterCases(item.cases, { ...all, context: 'pending' })
    expect(expected.map((entry) => entry.caseId)).toEqual([
      'R-REFUSAL-ANSWERED',
      'R-REFUSAL-REFUSED',
    ])
    expect(actual.map((entry) => entry.caseId)).toEqual([
      'R-ANSWER-REFUSED',
      'R-REFUSAL-REFUSED',
    ])
    expect(mismatch.map((entry) => entry.caseId)).toEqual([
      'R-ANSWER-REFUSED',
      'R-REFUSAL-ANSWERED',
    ])
    expect(pending.map((entry) => entry.caseId)).toEqual([
      'R-ANSWER-REFUSED',
      'R-REFUSAL-REFUSED',
    ])
  })

  it('filters by actual state, scenario and search query', () => {
    const item = batch('R1-STATES-001')
    const filtered = filterCases(item.cases, {
      ...all,
      scenario: 'coreference',
    })
    expect(filtered.map((entry) => entry.caseId)).toEqual(['S-MULTI'])

    const pending = filterCases(item.cases, {
      ...all,
      context: 'pending',
    })
    expect(pending.map((entry) => entry.caseId)).toEqual(['S-NA', 'S-PEND'])

    const query = filterCases(item.cases, {
      ...all,
      query: '裁判调用失败',
    })
    expect(query.map((entry) => entry.caseId)).toEqual(['S-FAIL'])
  })

  it('excludes failed and skipped refusal questions from mismatch counts and filters', () => {
    const cases = batch('R1-STATES-001').cases
      .filter(item => item.state === 'error' || item.state === 'unsupported_multi_turn')
      .map(item => ({ ...item, expectedRefusal: true }))
    expect(cases).toHaveLength(2)
    expect(summarizeCases(cases).refusalMismatchCases).toBe(0)
    expect(filterCases(cases, { ...all, refusal: 'mismatch' })).toEqual([])
  })

  it('only labels the whole metric pending when every included case lacks context', () => {
    const pending = batch('R1-STATES-001').cases.filter(item => item.flags.pendingContext)
    expect(summarizeCases(pending).generation.faithfulness.valueLabel).toBe('待补充上下文')
    const mixed = summarizeCases([...pending, ...batch('R1-Q1-001').cases])
    expect(mixed.generation.faithfulness).toMatchObject({
      pendingContextCount: 2, totalCount: 3, valueLabel: '未评分', meanKind: 'not_run',
    })
  })

  it('maps backend scenarios without inferring refusal from a boundary label', () => {
    expect(['single_hop', 'multi_hop', 'refusal', 'coreference', 'boundary'].map(scenarioLabel))
      .toEqual(['正向问答', '多跳推理', '预期拒答', '指代消解', '边界场景'])
  })
})
