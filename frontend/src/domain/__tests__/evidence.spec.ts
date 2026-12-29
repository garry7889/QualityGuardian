import { describe, expect, it } from 'vitest'
import { sampleBatches } from '@/api/sampleData'
import { buildRetrievalEvidence } from '@/domain/evidence'

function batch(batchId: string) {
  const found = sampleBatches.find((item) => item.batchId === batchId)
  if (!found) throw new Error(`missing batch ${batchId}`)
  return found
}

describe('R1 retrieval evidence', () => {
  it('shows Q1 hit B, missed A, duplicate B and the two fractions', () => {
    const q1 = batch('R1-Q1-001')
    const evidence = buildRetrievalEvidence(q1.cases[0], q1.k)

    expect(evidence.available).toBe(true)
    expect(evidence.hitIds).toEqual(['B'])
    expect(evidence.missedIds).toEqual(['A'])
    expect(evidence.duplicateIds).toEqual(['B'])
    expect(evidence.recallFraction).toBe('1/2')
    expect(evidence.precisionFraction).toBe('1/3')
    expect(evidence.rankedRows).toHaveLength(3)
    expect(evidence.rankedRows[2]).toMatchObject({ rank: 3, id: 'B', duplicate: true })
  })

  it('keeps an empty ranking as valid evidence and reports zero fractions', () => {
    const zero = batch('R1-ZERO-001')
    const evidence = buildRetrievalEvidence(zero.cases[0], zero.k)

    expect(evidence.available).toBe(true)
    expect(evidence.topKIds).toEqual([])
    expect(evidence.hits).toBe(0)
    expect(evidence.missedIds).toEqual(['A'])
    expect(evidence.recallFraction).toBe('0/1')
    expect(evidence.precisionFraction).toBe('0/3')
  })

  it('does not produce a precision fraction for an expected refusal', () => {
    const states = batch('R1-STATES-001')
    const refusalCase = states.cases.find((item) => item.caseId === 'S-NA')
    if (!refusalCase) throw new Error('missing S-NA')
    const evidence = buildRetrievalEvidence(refusalCase, states.k)

    expect(evidence.available).toBe(true)
    expect(evidence.referenceIds).toEqual([])
    expect(evidence.recallFraction).toBe('—')
    expect(evidence.precisionFraction).toBe('—')
  })

  it('does not invent ranking evidence when the upstream ranking is missing', () => {
    const states = batch('R1-STATES-001')
    const missingCase = states.cases.find((item) => item.caseId === 'S-MISS')
    if (!missingCase) throw new Error('missing S-MISS')
    const evidence = buildRetrievalEvidence(missingCase, states.k)

    expect(evidence.available).toBe(false)
    expect(evidence.topKIds).toBeNull()
    expect(evidence.rankedRows).toEqual([])
    expect(evidence.recallFraction).toBe('—')
    expect(evidence.precisionFraction).toBe('—')
  })

  it('keeps the original ranks but ignores hits and duplicates beyond k', () => {
    const item = structuredClone(batch('R1-Q1-001').cases[0])
    item.response.rankedChunkIds = ['B', 'C', 'B', 'A', 'C']
    const evidence = buildRetrievalEvidence(item, 3)
    expect(evidence.hitIds).toEqual(['B'])
    expect(evidence.missedIds).toEqual(['A'])
    expect(evidence.duplicateIds).toEqual(['B'])
    expect(evidence.rankedRows.slice(2)).toEqual([
      { rank: 3, id: 'B', hit: false, duplicate: true },
      { rank: 4, id: 'A', hit: false, duplicate: false },
      { rank: 5, id: 'C', hit: false, duplicate: false },
    ])
  })
})
