import { describe, expect, it } from 'vitest'
import { q1Batch } from '@/api/sampleData'

describe('upstream adapter contract', () => {
  it('maps the Q1 fixture to the internal model', () => {
    expect(q1Batch.batchId).toBe('R1-Q1-001')
    expect(q1Batch.indexVersion).toBe('mock-v1')
    expect(q1Batch.k).toBe(3)
    expect(q1Batch.caseCount).toBe(1)
    expect(q1Batch.cases).toHaveLength(1)

    const q1 = q1Batch.cases[0]
    expect(q1.caseId).toBe('Q1')
    expect(q1.referenceChunkIds).toEqual(['A', 'B'])
    expect(q1.response.rankedChunkIds).toEqual(['B', 'C', 'B'])
    expect(q1.response.generationContext).toEqual([
      '甲类设备每 90 天维护一次。',
      '乙类设备每 30 天维护一次。',
    ])
    expect(q1.retrieval.recallAtK).toMatchObject({ status: 'valid', value: 0.5 })
    expect(q1.retrieval.precisionAtK.value).toBeCloseTo(1 / 3, 10)
    expect(q1.generation.faithfulness).toMatchObject({ status: 'not_run', value: null })
    expect(q1.generation.relevancy).toMatchObject({ status: 'not_run', value: null })
  })

  it('does not leak upstream snake_case field names into the internal case', () => {
    const q1 = q1Batch.cases[0]
    expect(Object.keys(q1)).not.toContain('case_id')
    expect(Object.keys(q1)).not.toContain('reference_chunk_ids')
    expect(Object.keys(q1.response)).not.toContain('ranked_chunk_ids')
    expect(Object.keys(q1.retrieval)).toContain('recallAtK')
    expect(Object.keys(q1.generation)).toContain('faithfulness')
  })
})
