import { describe, expect, it } from 'vitest'
import { sampleBatches } from '@/api/sampleData'
import { countUnscoredMetrics, filterCases, summarizeCases } from '@/domain/summarize'

function batch(batchId: string) {
  const found = sampleBatches.find((item) => item.batchId === batchId)
  if (!found) throw new Error(`missing batch ${batchId}`)
  return found
}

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

  it('counts all five metric states and excludes unsupported multi-turn cases', () => {
    const item = batch('R1-STATES-001')
    const summary = summarizeCases(item.cases, item.k)

    expect(summary.includedCases).toBe(5)
    expect(summary.excludedCases).toBe(1)
    expect(summary.refusedCases).toBe(1)
    expect(summary.retrieval.recallAtK.validCount).toBe(3)
    expect(summary.retrieval.recallAtK.zeroCount).toBe(1)
    expect(summary.retrieval.recallAtK.notApplicableCount).toBe(1)
    expect(summary.retrieval.recallAtK.missingCount).toBe(1)
    expect(summary.generation.faithfulness.notRunCount).toBe(3)
    expect(summary.generation.faithfulness.pendingContextCount).toBe(1)
    expect(summary.generation.faithfulness.scoringFailedCount).toBe(1)
    expect(summary.generation.faithfulness.notApplicableCount).toBe(1)
  })

  it('filters by batch case fields and scenario', () => {
    const item = batch('R1-STATES-001')
    const filtered = filterCases(item.cases, {
      scenario: 'coreference',
      status: 'all',
      query: '',
    })
    expect(filtered.map((entry) => entry.caseId)).toEqual(['S-MULTI'])

    const pending = filterCases(item.cases, {
      scenario: 'all',
      status: 'pending_context',
      query: '',
    })
    expect(pending.map((entry) => entry.caseId)).toEqual(['S-PEND'])

    const query = filterCases(item.cases, {
      scenario: 'all',
      status: 'all',
      query: '评分失败',
    })
    expect(query.map((entry) => entry.caseId)).toEqual(['S-FAIL'])
  })
})
