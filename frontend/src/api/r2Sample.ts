import type { EvaluationBatch } from '@/domain/types'
import type { Attempt, Review } from '@/domain/judgment'
import type { QualityApi, RawCaseBundle, RawScore } from './types'
import { adaptRawBatch } from './adapters'

const batchId = 'R2-DEMO'
const valid = (value: number): RawScore => ({ status: 'valid', value })
const na: RawScore = { status: 'not_applicable', value: null }
const off: RawScore = { status: 'not_run', value: null }
const failed: RawScore = { status: 'failed', value: null, reason: 'timeout' }

export function createDemo(base: EvaluationBatch) {
  const source = base.chunks.map(c => c.text)
  const reviews: Review[] = []
  const history = new Map<string, Attempt[]>()
  function row(n: number, scenario: string, question: string, truth: string, answer: string,
    refs: string[], ranking: string[], scores: RawScore[], reason: string): RawCaseBundle {
    const id = 'D0' + n
    const [recall, precision, faithfulness, relevancy] = scores
    const refusal = scenario === 'refusal'
    const contexts = source.filter((_, i) => ranking.includes(base.chunks[i].id))
    const tool = faithfulness.value === null ? null : n === 1 ? 1 : faithfulness.value
    return {
      case: { case_id: id, scenario, question, ground_truth: truth,
        index_version: base.indexVersion, reference_chunk_ids: refs },
      response: {
        case_id: id, request_id: 'demo-' + n, index_version: base.indexVersion, ranking_stage: 'post_rerank',
        ranked_chunk_ids: ranking, generation_context: contexts, answer, citations: ranking,
        status: refusal ? 'refused' : 'answered', latency_ms: 320,
      },
      status: 'succeeded',
      // Explicit synthetic checks, independent of judge and retrieval scores.
      business: {
        adapter: 'mock', revision: 1, first_ms: null, latency_ms: 320,
        correct: [2, 3, 5].includes(n), citation_status: 'unmapped',
        pairs: 0, supported: 0, invalid: 0,
      },
      scores: { recall, precision, faithfulness, relevancy },
      score_refs: {
        faithfulness: { score_id: n * 10 + 1, revision: 1 },
        relevancy: { score_id: n * 10 + 2, revision: 1 },
      },
      judge: {
        faithfulness: n === 1 ? {
          reason: '两条事实中仅设备类别有证据。',
          facts: [
            { statement: source[0], supported: true, context_index: 0, quote: source[0] },
            { statement: '维护周期为 30 天。', supported: false, context_index: null, quote: null },
          ],
        } : { reason: refusal ? '拒答没有可拆解的事实。' : '按实际入模片段核对。' },
        relevancy: { reason },
      },
      ragas: { status: tool == null ? 'not_applicable' : 'valid', value: tool,
        custom: faithfulness.value, delta: tool == null ? null : tool - faithfulness.value!,
        version: '0.4.3 · 模拟', exclusion: tool == null ? 'no_facts' : undefined },
    }
  }
  const recovered = row(5, 'single_hop', '乙类设备多久维护一次？', source[2], source[2],
    ['C'], ['C'], [valid(1), valid(1/3), valid(1), valid(1)], '直接回答了维护周期。')
  const timeout: RawCaseBundle = {
    case: recovered.case, response: { ...recovered.response, status: 'error', answer: '', citations: [],
      generation_context: null, ranked_chunk_ids: null, latency_ms: null, request_id: 'timeout-3' },
    business: null, status: 'failed', error: 'timeout',
    scores: { recall: failed, precision: failed, faithfulness: off, relevancy: off },
  }
  const rows: RawCaseBundle[] = [
    row(1, 'multi_hop', 'QG-1 属于哪类设备，多久维护一次？', source[0] + source[1],
      'QG-1 属于甲类设备，每 30 天维护一次。', ['A','B'], ['A'],
      [valid(0.5), valid(1/3), valid(0.5), valid(1)], '类别与维护周期均有回答，事实依据另行核验。'),
    row(2, 'single_hop', '甲类设备多久维护一次？', source[1], source[1], ['B'], ['B','C'],
      [valid(1), valid(1/3), valid(1), valid(1)], '回答直接给出 90 天的周期。'),
    row(3, 'refusal', 'QG-1 的采购价格是多少？', '资料未提及价格。', '资料不足，无法确认价格。', [], ['A'],
      [na, na, na, valid(1)], '资料不含价格，拒答符合预期。'),
    row(4, 'coreference', 'QG-1 是甲类设备。它的维护周期是多久？', source[1], '甲类设备需要维护。', ['B'], ['B'],
      [valid(1), valid(1/3), valid(1), valid(0.5)], '识别了指代对象，但没有说明周期。'),
    timeout,
    row(6, 'multi_hop', 'QG-1 属于哪类，维护周期是多少？', source[0] + source[1], '乙类每 30 天维护一次。',
      ['A','B'], ['C'], [valid(0), valid(0), valid(1), valid(0)], '事实有据，但没有回答 QG-1 的问题。'),
  ]
  const parse = (cases: RawCaseBundle[]) => adaptRawBatch({
    batch_id: batchId, dataset_version: 'demo-v2', index_version: base.indexVersion,
    k: 3, case_count: cases.length, title: '设备维护问答评测', created_at: '2026-12-29',
    description: '合成数据 · 重跑和复核仅在当前页面会话中生效。',
    cases, chunks: { index_version: base.indexVersion, source: 'manual.md', children: base.chunks },
    source_text: base.sourceText, source_file: base.sourceFile,
  })
  const batch = parse(rows)
  for (const c of batch.cases) {
    history.set(c.caseId, c.finalFailed ? [1,2,3].map(sequence => ({
      group: 1, sequence, status: 'failed', error: 'timeout', duration: 5000, requestId: 'timeout-' + sequence,
    })) : [{ group: 1, sequence: 1, status: c.state, duration: 320, requestId: c.response.requestId }])
  }
  const actions: Omit<QualityApi, 'getBatch' | 'listBatches'> = {
    async history(id, caseId) { return id === batchId ? history.get(caseId) ?? [] : [] },
    async reviews(scoreId) { return reviews.filter(r => r.scoreId === scoreId) },
    async review(opinion) {
      const record = { ...opinion, reviewId: reviews.length + 1, createdAt: new Date().toISOString() }
      reviews.push(record)
      return record
    },
    async retry(id) {
      const index = batch.cases.findIndex(c => c.finalFailed)
      if (id !== batchId || index < 0) throw new Error('没有可重跑的最终失败题。')
      await new Promise(resolve => setTimeout(resolve, 550))
      const item = parse([recovered]).cases[0]
      batch.cases[index] = item
      history.get(item.caseId)!.push({ group: 2, sequence: 1, status: 'answered', duration: 320,
        requestId: item.response.requestId })
      return { [item.caseId]: 2 }
    },
    async progress() { return { processed: rows.length, total: rows.length, failed: 0, checks: [] } },
  }
  return { batch, actions }
}
