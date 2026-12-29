import type { RawBatchPayload, RawCaseBundle, RawScore } from './types'
import { adaptRawBatch } from './adapters'

const texts = ['QG-1 属于甲类设备。', '甲类设备每 90 天维护一次。', '乙类设备每 30 天维护一次。']
const cases = [
  ['QG-1 属于哪一类设备？', texts[0], 'single_hop', 'A'],
  ['甲类设备的维护周期是多少？', texts[1], 'single_hop', 'B'],
  ['QG-1 的类型及维护周期是什么？', texts[0] + texts[1], 'multi_hop', 'AB'],
  ['乙类设备多久维护一次？', texts[2], 'single_hop', 'C'],
  ['QG-1 是甲类设备，它多久维护一次？', texts[1], 'coreference', 'B'],
  ['设备的保修价格是多少？', '资料未提供价格。', 'refusal', ''],
  ['QG-1 与乙类设备的维护周期各是多少？', texts.join(''), 'multi_hop', 'ABC'],
]
const rounds = [
  ['初始检索', 2, 512, false, true, ['CA','C','A','A','C','','AC']],
  ['关闭裁判', 3, 512, false, false, ['A','BC','CB','A','B','','AC']],
  ['重排试验', 3, 512, true, true, ['A','BC','AB','C','B','','AC']],
  ['小块索引', 3, 256, true, true, ['A','B','A','C','B','','ABC']],
  ['基线', 3, 512, false, true, ['A','B','AB','B','B','','BC']],
  ['扩大检索范围', 5, 512, false, true, ['C','B','AB','C','B','','ABC']],
] as const
const valid = (value: number): RawScore => ({ status: 'valid', value })
const na: RawScore = { status: 'not_applicable', value: null }
const off: RawScore = { status: 'not_run', value: null, reason: 'judge_disabled' }

// The reference set, ranking, context, and verdict are generated together.
export const rawRounds: RawBatchPayload[] = rounds.map(([title,k,size,rerank,judge,rankings], round) => {
  const id = 'R3-0' + (round + 1)
  const index = 'manual-' + size
  const chunk = (key: string) => size === 256 ? key + '-v2' : key
  const children = texts.map((text, i) => ({ id: chunk('ABC'[i]), text }))
  const items = cases.map(([question,truth,scenario,refs], i): RawCaseBundle => {
    const caseId = 'Q0' + (i+1)
    const keys = rankings[i]
    const hits = [...refs].filter(key => keys.includes(key)).length
    const full = hits === refs.length
    const refusal = !refs
    const lost = round === 5 && i === 1
    const omitted = round === 5 && i === 2
    const absent = (round === 5 && i === 4) || (round === 2 && i === 2)
    const contexts = absent ? null : lost ? [texts[2]] : [...keys].map(key => texts['ABC'.indexOf(key)])
    const answer = absent && i === 4 ? '这类设备需要维护，未确认周期。' : omitted ? texts[0] : lost ? texts[2] : full ? truth : '证据不足，无法完整回答。'
    const faithfulness = !judge ? off : absent
      ? { status: 'failed' as const, value: null, reason: 'context_missing' }
      : refusal || !full ? na : valid(1)
    const relevancy = !judge ? off : valid(lost || !full ? 0 : omitted || (absent && i === 4) ? 0.5 : 1)
    return {
      case: { case_id: caseId, question, scenario, ground_truth: truth, index_version: index,
        source_anchor: size === 256 && i === 6 ? undefined : 'manual/paragraph-' + (i + 1),
        reference_chunk_ids: [...refs].map(chunk) },
      status: 'succeeded',
      response: { case_id: caseId, request_id: id + '-' + caseId, index_version: index,
        ranking_stage: 'final', ranked_chunk_ids: [...keys].map(chunk), generation_context: contexts,
        status: refusal || !full ? 'refused' : 'answered', answer, citations: [] },
      scores: { recall: refusal ? na : valid(hits / refs.length), precision: refusal ? na : valid(hits / k),
        faithfulness, relevancy },
      judge: !judge ? {} : { relevancy: { reason: omitted ? '遗漏维护周期。' :
        lost ? '返回了乙类设备的信息。' : absent && i === 4 ? '未说明具体周期。' : !full ? '未完整回答。' : '对照问题核查回答。' } },
    }
  })
  return { batch_id: id, title, dataset_version: 'maintenance-v1', index_version: index,
    k, case_count: items.length, created_at: '2026-12-30T0' + (round + 1) + ':00:00Z',
    config: { top_k: k, chunk_size: size, rerank, judge_status: judge ? 'enabled' : 'not_run' }, ranking_stage: 'final',
    chunks: { source: 'manual.md', index_version: index, children }, source_text: texts.join('\n'),
    cases: items, description: 'R3 合成评测，用于演示趋势、共同有效题与退步复测。' }
})
export const exampleRounds = rawRounds.map(adaptRawBatch)
