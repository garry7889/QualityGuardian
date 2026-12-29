import { describe, expect, it } from 'vitest'
import { adaptRawBatch } from '@/api/adapters'
import { q1Batch } from '@/api/sampleData'
import type {
  RawBatchPayload,
  RawCase,
  RawCaseBundle,
  RawChunkSet,
  RawExpected,
  RawResponse,
  RawScores,
} from '@/api/types'
import { summarizeCases } from '@/domain/summarize'

const rawCase: RawCase = {
  case_id: 'T1',
  index_version: 'mock-v1',
  scenario: 'positive',
  question: '测试问题',
  ground_truth: '测试标准答案',
  reference_chunk_ids: ['A'],
}

const rawResponse: RawResponse = {
  case_id: 'T1',
  request_id: 'req-1',
  index_version: 'mock-v1',
  ranking_stage: 'post_rerank',
  ranked_chunk_ids: ['A'],
  generation_context: ['QG-1 属于甲类设备。'],
  answer: 'QG-1 属于甲类设备。',
  status: 'answered',
  citations: ['A'],
}

const rawExpected: RawExpected = {
  case_id: 'T1',
  k: 3,
  recall: 0.5,
  precision: 1 / 3,
  faithfulness: null,
  relevancy: null,
  judge_status: 'not_run',
}

const rawScores: RawScores = {
  recall: { status: 'valid', value: 0.5, reason: null },
  precision: { status: 'valid', value: 1 / 3, reason: null },
  faithfulness: { status: 'not_run', value: null, reason: 'judge_disabled' },
  relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
}

const rawChunks: RawChunkSet = {
  index_version: 'mock-v1',
  source: 'manual.md',
  parent_id: 'P1',
  children: [
    { id: 'A', text: 'QG-1 属于甲类设备。' },
    { id: 'B', text: '甲类设备每 90 天维护一次。' },
    { id: 'C', text: '乙类设备每 30 天维护一次。' },
  ],
}

function bundle(
  overrides: {
    case?: Partial<RawCase>
    response?: Partial<RawResponse>
    scores?: RawScores | null
    expected?: RawExpected | null
    error?: string | null
    status?: string
  } = {},
): RawCaseBundle {
  return {
    case: { ...rawCase, ...(overrides.case ?? {}) },
    response: { ...rawResponse, ...(overrides.response ?? {}) },
    expected: overrides.expected === undefined ? rawExpected : overrides.expected,
    scores: overrides.scores === undefined ? rawScores : overrides.scores,
    status: overrides.status ?? 'succeeded',
    error: overrides.error ?? null,
  }
}

function payload(bundles: RawCaseBundle[]): RawBatchPayload {
  return {
    batch_id: 'TEST-BATCH',
    title: '测试批次',
    dataset_version: 'test-v1',
    index_version: 'mock-v1',
    k: 3,
    case_count: bundles.length,
    created_at: '2026-12-29',
    cases: bundles,
    chunks: rawChunks,
    source_text: 'QG-1 属于甲类设备。\n甲类设备每 90 天维护一次。',
    source_file: 'manual.md',
  }
}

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
    expect(q1.expectedRefusal).toBe(false)
    expect(q1.actualRefusal).toBe(false)
  })

  it('keeps actual refusal when context is missing and maps context only to faithfulness', () => {
    const batch = adaptRawBatch(
      payload([
        bundle({
          case: { case_id: 'REF', scenario: 'refusal', reference_chunk_ids: [] },
          response: {
            status: 'refused',
            ranked_chunk_ids: [],
            generation_context: null,
          },
          scores: {
            recall: { status: 'not_applicable', value: null, reason: 'expected_refusal' },
            precision: { status: 'not_applicable', value: null, reason: 'expected_refusal' },
            faithfulness: { status: 'not_run', value: null, reason: 'context_missing' },
            relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
          },
        }),
      ]),
    )
    const refusal = batch.cases[0]

    expect(refusal.state).toBe('refused')
    expect(refusal.actualRefusal).toBe(true)
    expect(refusal.expectedRefusal).toBe(true)
    expect(refusal.flags.pendingContext).toBe(true)
    expect(refusal.retrieval.recallAtK.status).toBe('not_applicable')
    expect(refusal.retrieval.precisionAtK.status).toBe('not_applicable')
    expect(refusal.generation.faithfulness.transition).toBe('context_missing')
    expect(refusal.generation.relevancy.transition).toBeUndefined()
    expect(refusal.generation.relevancy.status).toBe('not_run')

    const summary = summarizeCases(batch.cases, batch.k)
    expect(summary.actualRefusalCases).toBe(1)
    expect(summary.expectedRefusalCases).toBe(1)
    expect(summary.refusalMismatchCases).toBe(0)
  })

  it('keeps expected refusal retrieval not-applicable when the model answers', () => {
    const batch = adaptRawBatch(
      payload([
        bundle({
          case: { case_id: 'REF', scenario: 'refusal', reference_chunk_ids: [] },
          response: {
            status: 'answered',
            ranked_chunk_ids: [],
            generation_context: null,
          },
          scores: {
            recall: { status: 'not_applicable', value: null, reason: 'expected_refusal' },
            precision: { status: 'not_applicable', value: null, reason: 'expected_refusal' },
            faithfulness: { status: 'not_run', value: null, reason: 'context_missing' },
            relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
          },
        }),
      ]),
    )
    const refusal = batch.cases[0]

    expect(refusal.state).toBe('answered')
    expect(refusal.expectedRefusal).toBe(true)
    expect(refusal.actualRefusal).toBe(false)
    expect(refusal.retrieval.recallAtK.status).toBe('not_applicable')
    expect(refusal.retrieval.precisionAtK.status).toBe('not_applicable')

    const mixed = summarizeCases([q1Batch.cases[0], refusal], 3)
    expect(mixed.retrieval.validCaseCount).toBe(1)
    expect(mixed.retrieval.recallAtK.validCount).toBe(1)
    expect(mixed.retrieval.precisionAtK.validCount).toBe(1)
    expect(mixed.retrieval.recallAtK.average).toBe(0.5)
    expect(mixed.retrieval.precisionAtK.average).toBeCloseTo(1 / 3, 10)
    expect(mixed.expectedRefusalCases).toBe(1)
    expect(mixed.actualRefusalCases).toBe(0)
    expect(mixed.refusalMismatchCases).toBe(1)
  })

  it('preserves unsupported multi-turn and execution-error states', () => {
    const batch = adaptRawBatch(
      payload([
        bundle({
          case: { case_id: 'MULTI', scenario: 'coreference' },
          response: {
            status: 'unsupported_multi_turn',
            ranked_chunk_ids: null,
            generation_context: null,
          },
          scores: {
            recall: { status: 'not_applicable', value: null, reason: 'multi_turn_unsupported' },
            precision: { status: 'not_applicable', value: null, reason: 'multi_turn_unsupported' },
            faithfulness: { status: 'not_run', value: null, reason: 'judge_disabled' },
            relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
          },
          error: 'multi_turn_unsupported',
        }),
        bundle({
          case: { case_id: 'ERROR' },
          response: {
            status: 'error',
            ranked_chunk_ids: null,
            generation_context: null,
          },
          scores: {
            recall: { status: 'failed', value: null, reason: 'index_version_mismatch' },
            precision: { status: 'failed', value: null, reason: 'index_version_mismatch' },
            faithfulness: { status: 'not_run', value: null, reason: 'judge_disabled' },
            relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
          },
          error: 'index_version_mismatch',
          status: 'failed',
        }),
      ]),
    )
    const multi = batch.cases[0]
    const failed = batch.cases[1]

    expect(multi.state).toBe('unsupported_multi_turn')
    expect(multi.response.status).toBe('unsupported_multi_turn')
    expect(multi.includeInSingleTurnSummary).toBe(false)
    expect(multi.retrieval.recallAtK.transition).toBe('multi_turn_unsupported')
    expect(multi.generation.faithfulness.status).toBe('not_run')
    expect(multi.flags.pendingContext).toBe(false)
    expect(multi.flags.missingRanking).toBe(false)

    expect(failed.state).toBe('error')
    expect(failed.response.status).toBe('error')
    expect(failed.executionError).toBe('index_version_mismatch')
    expect(failed.retrieval.recallAtK.status).toBe('scoring_failed')
    expect(failed.generation.faithfulness.status).toBe('not_run')
    expect(failed.flags.missingRanking).toBe(false)
    expect(failed.flags.scoringFailed).toBe(true)
  })

  it('uses scores rather than expected values and keeps relevance independent of context', () => {
    const batch = adaptRawBatch(
      payload([
        bundle({
          response: { generation_context: null },
          scores: {
            recall: { status: 'valid', value: 0.75, reason: null },
            precision: { status: 'valid', value: 0.25, reason: null },
            faithfulness: { status: 'not_run', value: null, reason: 'context_missing' },
            relevancy: { status: 'valid', value: 0.4, reason: null },
          },
          expected: { ...rawExpected, recall: 0.99, precision: 0.99 },
        }),
      ]),
    )
    const item = batch.cases[0]
    const summary = summarizeCases(batch.cases, batch.k)

    expect(item.retrieval.recallAtK.value).toBe(0.75)
    expect(item.retrieval.precisionAtK.value).toBe(0.25)
    expect(item.flags.pendingContext).toBe(true)
    expect(item.generation.faithfulness).toMatchObject({
      status: 'not_run',
      transition: 'context_missing',
    })
    expect(item.generation.relevancy).toMatchObject({ status: 'valid', value: 0.4 })
    expect(summary.generation.faithfulness.average).toBeNull()
    expect(summary.generation.relevancy.average).toBe(0.4)
    expect(summary.generation.relevancy.validCount).toBe(1)
  })

  it('flags contradictory or missing refusal annotations instead of inferring them', () => {
    const refusalWithReferences = adaptRawBatch(
      payload([
        bundle({
          case: { scenario: 'refusal', reference_chunk_ids: ['A'] },
        }),
      ]),
    ).cases[0]
    const answerableWithoutReferences = adaptRawBatch(
      payload([
        bundle({
          case: { scenario: 'positive', reference_chunk_ids: [] },
          response: { ranked_chunk_ids: [], generation_context: [] },
        }),
      ]),
    ).cases[0]
    const missingScenario = adaptRawBatch(
      payload([
        bundle({
          case: { scenario: '' },
          response: { ranked_chunk_ids: [], generation_context: [] },
        }),
      ]),
    ).cases[0]

    expect(refusalWithReferences.expectedRefusal).toBe(true)
    expect(refusalWithReferences.dataWarning).toBe('refusal_with_references')
    expect(answerableWithoutReferences.expectedRefusal).toBe(false)
    expect(answerableWithoutReferences.dataWarning).toBe('answerable_without_references')
    expect(missingScenario.expectedRefusal).toBeNull()
    expect(missingScenario.dataWarning).toBe('missing_scenario')
  })

  it('falls back to explicit intent instead of actual refusal when scores are absent', () => {
    const batch = adaptRawBatch(
      payload([
        bundle({
          case: { case_id: 'FALLBACK', scenario: 'refusal', reference_chunk_ids: [] },
          response: {
            status: 'answered',
            ranked_chunk_ids: [],
            generation_context: null,
          },
          scores: null,
          expected: {
            ...rawExpected,
            recall: null,
            precision: null,
          },
        }),
      ]),
    )
    const item = batch.cases[0]

    expect(item.state).toBe('answered')
    expect(item.expectedRefusal).toBe(true)
    expect(item.actualRefusal).toBe(false)
    expect(item.retrieval.recallAtK.status).toBe('not_applicable')
    expect(item.retrieval.precisionAtK.status).toBe('not_applicable')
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
