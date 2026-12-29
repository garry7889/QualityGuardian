import { afterEach, describe, expect, it, vi } from 'vitest'
import { createHttpQualityApi } from '@/api/httpApi'
import type { RawBatchPayload } from '@/api/types'

const rawBatch: RawBatchPayload = {
  batch_id: 'R1-HTTP-001',
  title: '后端 HTTP 契约样例',
  dataset_version: 'dataset-v1',
  index_version: 'index-v1',
  ranking_stage: 'post_rerank',
  k: 3,
  case_count: 1,
  created_at: '2026-12-29',
  cases: [
    {
      case: {
        case_id: 'Q1',
        index_version: 'index-v1',
        scenario: 'multi_hop',
        question: 'QG-1 属于哪一类设备，多久维护一次？',
        ground_truth: 'QG-1 属于甲类设备，每 90 天维护一次。',
        reference_chunk_ids: ['A', 'B'],
      },
      response: {
        case_id: 'Q1',
        request_id: 'req-1',
        index_version: 'index-v1',
        ranking_stage: 'post_rerank',
        ranked_chunk_ids: ['B', 'C', 'B'],
        generation_context: ['甲类设备每 90 天维护一次。', '乙类设备每 30 天维护一次。'],
        answer: '甲类设备每 90 天维护一次，但无法确认 QG-1 的类别。',
        status: 'answered',
        citations: ['B'],
      },
      scores: {
        recall: { status: 'valid', value: 0.5, reason: null },
        precision: { status: 'valid', value: 1 / 3, reason: null },
        faithfulness: { status: 'not_run', value: null, reason: 'judge_disabled' },
        relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
      },
    },
  ],
  chunks: {
    index_version: 'index-v1',
    source: 'manual.md',
    parent_id: 'P1',
    children: [
      { id: 'A', text: 'QG-1 属于甲类设备。' },
      { id: 'B', text: '甲类设备每 90 天维护一次。' },
      { id: 'C', text: '乙类设备每 30 天维护一次。' },
    ],
  },
  source_text: 'QG-1 属于甲类设备。',
  source_file: 'manual.md',
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('HTTP data source boundary', () => {
  it('uses the confirmed R1 batch endpoints and maps backend scores', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            {
              batch_id: 'R1-HTTP-001',
              title: '后端 HTTP 契约样例',
              dataset_version: 'dataset-v1',
              index_version: 'index-v1',
              ranking_stage: 'post_rerank',
              k: 3,
              case_count: 1,
              created_at: '2026-12-29',
            },
          ],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => rawBatch,
      })
    vi.stubGlobal('fetch', fetchMock)

    const api = createHttpQualityApi('http://backend.test/')
    const batches = await api.listBatches()
    const batch = await api.getBatch('R1-HTTP-001')

    expect(batches).toHaveLength(1)
    expect(batches[0].batchId).toBe('R1-HTTP-001')
    expect(fetchMock.mock.calls[0][0]).toBe(
      'http://backend.test/api/v1/evaluation/batches',
    )
    expect(fetchMock.mock.calls[1][0]).toBe(
      'http://backend.test/api/v1/evaluation/batches/R1-HTTP-001',
    )
    expect(batch.cases[0].retrieval.recallAtK.value).toBe(0.5)
    expect(batch.cases[0].retrieval.precisionAtK.value).toBeCloseTo(1 / 3, 10)
    expect(batch.cases[0].generation.faithfulness.status).toBe('not_run')
    expect(batch.cases[0].expectedRefusal).toBe(false)
  })
})
