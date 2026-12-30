import { exampleRounds } from './r3Sample'
import { createDemo } from './r2Sample'
import exampleCase from '../../../examples/evaluation/case.json'
import exampleExpected from '../../../examples/evaluation/expected.json'
import exampleChunks from '../../../examples/knowledge/chunks.json'
import exampleManual from '../../../examples/knowledge/manual.md?raw'
import exampleResponse from '../../../examples/qa/response.json'
import type {
  BatchMeta,
  CaseState,
  EvaluationBatch,
  EvaluationCase,
  GenerationMetrics,
  KnowledgeChunk,
  MetricValue,
  ResponseRecord,
  RetrievalMetrics,
} from '@/domain/types'
import { adaptRawBatch } from './adapters'
import type {
  RawBatchPayload,
  RawCase,
  RawChunkSet,
  RawExpected,
  RawResponse,
  RawScores,
} from './types'

const q1Raw: RawBatchPayload = {
  batch_id: 'R1-Q1-001',
  title: 'Q1 离线验收样例',
  dataset_version: 'q1-offline-v1',
  index_version: (exampleCase as RawCase).index_version,
  k: (exampleExpected as RawExpected).k,
  case_count: 1,
  created_at: '2026-12-28',
  description: '使用 examples 中的固定 Q1 样例，仅用于离线看板验收；生成指标未评分。',
  cases: [
    {
      case: exampleCase as RawCase,
      response: exampleResponse as RawResponse,
      expected: exampleExpected as RawExpected,
      scores: {
        recall: { status: 'valid', value: (exampleExpected as RawExpected).recall, reason: null },
        precision: { status: 'valid', value: (exampleExpected as RawExpected).precision, reason: null },
        faithfulness: { status: 'not_run', value: null, reason: 'judge_disabled' },
        relevancy: { status: 'not_run', value: null, reason: 'judge_disabled' },
      } satisfies RawScores,
    },
  ],
  chunks: exampleChunks as RawChunkSet,
  source_text: exampleManual,
  source_file: 'examples/knowledge/manual.md',
}

export const q1Batch: EvaluationBatch = adaptRawBatch(q1Raw)

const chunks: KnowledgeChunk[] = q1Batch.chunks
const mockIndexVersion = q1Batch.indexVersion

function valid(value: number, reason?: string): MetricValue {
  return { status: 'valid', value, reason }
}

function notApplicable(reason: string, transition?: MetricValue['transition']): MetricValue {
  return { status: 'not_applicable', value: null, reason, transition }
}

function missing(reason: string): MetricValue {
  return { status: 'missing', value: null, reason }
}

function scoringFailed(reason: string): MetricValue {
  return { status: 'scoring_failed', value: null, reason }
}

function notRun(reason: string, transition?: MetricValue['transition']): MetricValue {
  return { status: 'not_run', value: null, reason, transition }
}

interface SyntheticCaseInput {
  batchId: string
  caseId: string
  scenario: string
  question: string
  groundTruth: string
  referenceChunkIds: string[]
  rankedChunkIds: string[] | null
  generationContext: string[] | null
  answer: string
  responseStatus: ResponseRecord['status']
  state: CaseState
  executionError?: string | null
  dataWarning?: string | null
  retrieval: RetrievalMetrics
  generation: GenerationMetrics
  citations?: string[]
  includeInSingleTurnSummary?: boolean
}

function makeCase(input: SyntheticCaseInput): EvaluationCase {
  const multiTurn = input.state === 'unsupported_multi_turn'
  const executionError = input.executionError ?? null
  const pendingContext =
    !multiTurn &&
    !executionError &&
    input.state !== 'error' &&
    (input.generationContext === null || input.generationContext.length === 0)
  const expectedRefusal = input.scenario ? input.scenario === 'refusal' : null
  const actualRefusal = input.responseStatus === 'refused'
  let dataWarning = input.dataWarning ?? null
  if (dataWarning === null) {
    if (expectedRefusal === null) dataWarning = 'missing_scenario'
    else if (expectedRefusal && input.referenceChunkIds.length > 0) dataWarning = 'refusal_with_references'
    else if (!expectedRefusal && input.referenceChunkIds.length === 0) {
      dataWarning = 'answerable_without_references'
    }
  }
  const allMetricValues = [
    input.retrieval.recallAtK,
    input.retrieval.precisionAtK,
    input.generation.faithfulness,
    input.generation.relevancy,
  ]
  const scoringFailedFlag = allMetricValues.some((value) => value.status === 'scoring_failed')
  const missingRanking =
    !multiTurn &&
    input.state !== 'error' &&
    (input.retrieval.recallAtK.status === 'missing' ||
      input.retrieval.precisionAtK.status === 'missing')
  return {
    caseId: input.caseId,
    batchId: input.batchId,
    indexVersion: mockIndexVersion,
    scenario: input.scenario,
    question: input.question,
    groundTruth: input.groundTruth,
    referenceChunkIds: input.referenceChunkIds,
    response: {
      requestId: `mock-${input.caseId}`,
      rankingStage: 'post_rerank',
      rankedChunkIds: input.rankedChunkIds,
      generationContext: input.generationContext,
      answer: input.answer,
      status: input.responseStatus,
      citations: input.citations ?? [],
      latencyMs: null,
    },
    retrieval: input.retrieval,
    generation: input.generation,
    state: input.state,
    expectedRefusal,
    actualRefusal,
    executionError,
    dataWarning,
    flags: {
      pendingContext,
      multiTurnUnsupported: multiTurn,
      missingRanking,
      scoringFailed: scoringFailedFlag,
    },
    includeInSingleTurnSummary: input.includeInSingleTurnSummary ?? !multiTurn,
  }
}

function batch(
  meta: BatchMeta,
  cases: EvaluationCase[],
): EvaluationBatch {
  return {
    ...meta,
    caseCount: cases.length,
    cases,
    chunks,
    sourceText: q1Batch.sourceText,
    sourceFile: q1Batch.sourceFile,
  }
}

const notRunGeneration: GenerationMetrics = {
  faithfulness: notRun('自动裁判未运行'),
  relevancy: notRun('自动裁判未运行'),
}

const statesBatchId = 'R1-STATES-001'
const noValidBatchId = 'R1-NO-VALID-001'
const zeroBatchId = 'R1-ZERO-001'

const stateCases: EvaluationCase[] = [
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-ZERO',
    scenario: 'positive',
    question: '可答题明确返回空排名时，检索分数应该显示什么？',
    groundTruth: '应显示有效 0 分，而不是无数据或不适用。',
    referenceChunkIds: ['A'],
    rankedChunkIds: [],
    generationContext: ['QG-1 属于甲类设备。'],
    answer: '本轮没有检索到相关片段。',
    responseStatus: 'answered',
    state: 'answered',
    retrieval: { recallAtK: valid(0, '可答题明确返回空排名'), precisionAtK: valid(0, '可答题明确返回空排名') },
    generation: notRunGeneration,
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-NA',
    scenario: 'refusal',
    question: '知识库没有证据时应该怎么回答？',
    groundTruth: '应明确说明资料不足，不猜测。',
    referenceChunkIds: [],
    rankedChunkIds: [],
    generationContext: [],
    answer: '资料不足，无法回答。',
    responseStatus: 'refused',
    state: 'refused',
    retrieval: {
      recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
    },
    generation: {
      faithfulness: notRun('待补充上下文，暂不可评测', 'context_missing'),
      relevancy: notRun('自动裁判未运行'),
    },
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-MISS',
    scenario: 'positive',
    question: '响应中缺少有序排名时，检索得分应该怎么显示？',
    groundTruth: '应显示数据缺失并排除出有效题集。',
    referenceChunkIds: ['A'],
    rankedChunkIds: null,
    generationContext: ['QG-1 属于甲类设备。'],
    answer: '该次响应没有返回检索排名。',
    responseStatus: 'answered',
    state: 'answered',
    retrieval: {
      recallAtK: missing('上游未返回有序检索排名'),
      precisionAtK: missing('上游未返回有序检索排名'),
    },
    generation: notRunGeneration,
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-FAIL',
    scenario: 'multi_hop',
    question: '裁判调用失败时，生成指标应该怎么显示？',
    groundTruth: '应显示评分失败，不能写成 0 分。',
    referenceChunkIds: ['A'],
    rankedChunkIds: ['A', 'C', 'B'],
    generationContext: ['QG-1 属于甲类设备。', '甲类设备每 90 天维护一次。'],
    answer: 'QG-1 属于甲类设备。',
    responseStatus: 'answered',
    state: 'answered',
    citations: ['A'],
    retrieval: { recallAtK: valid(1), precisionAtK: valid(1 / 3) },
    generation: {
      faithfulness: scoringFailed('裁判调用失败'),
      relevancy: scoringFailed('裁判调用失败'),
    },
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-PEND',
    scenario: 'positive',
    question: '上游没有返回实际入模上下文时，忠实度应该怎么显示？',
    groundTruth: '应显示待补充上下文，忠实度暂不可评。',
    referenceChunkIds: ['A'],
    rankedChunkIds: ['A'],
    generationContext: null,
    answer: 'QG-1 属于甲类设备。',
    responseStatus: 'answered',
    state: 'answered',
    citations: ['A'],
    retrieval: { recallAtK: valid(1), precisionAtK: valid(1 / 3) },
    generation: {
      faithfulness: notRun('待补充上下文，暂不可评测', 'context_missing'),
      relevancy: notRun('自动裁判未运行'),
    },
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-MULTI',
    scenario: 'coreference',
    question: '那它多久维护一次？',
    groundTruth: '需结合上一轮指代对象回答，当前接口不支持多轮。',
    referenceChunkIds: ['B'],
    rankedChunkIds: null,
    generationContext: null,
    answer: '当前接口暂不支持多轮历史。',
    responseStatus: 'unsupported_multi_turn',
    state: 'unsupported_multi_turn',
    executionError: 'multi_turn_unsupported',
    retrieval: {
      recallAtK: notApplicable('当前接口暂不支持多轮', 'multi_turn_unsupported'),
      precisionAtK: notApplicable('当前接口暂不支持多轮', 'multi_turn_unsupported'),
    },
    generation: {
      faithfulness: notRun('自动裁判未运行'),
      relevancy: notRun('自动裁判未运行'),
    },
    includeInSingleTurnSummary: false,
  }),
  makeCase({
    batchId: statesBatchId,
    caseId: 'S-ERROR',
    scenario: 'positive',
    question: '执行失败时，题目状态和检索指标应该怎么显示？',
    groundTruth: '应显示执行失败；检索指标评分失败，不能写成 0 分。',
    referenceChunkIds: ['A'],
    rankedChunkIds: null,
    generationContext: null,
    answer: '',
    responseStatus: 'error',
    state: 'error',
    executionError: 'index_version_mismatch',
    retrieval: {
      recallAtK: scoringFailed('执行失败，未能完成检索评分'),
      precisionAtK: scoringFailed('执行失败，未能完成检索评分'),
    },
    generation: {
      faithfulness: notRun('问答执行失败，裁判未运行'),
      relevancy: notRun('问答执行失败，裁判未运行'),
    },
  }),
]

const statesBatch = batch(
  {
    batchId: statesBatchId,
    title: 'R1 五态与过渡状态演示',
    datasetVersion: 'r1-states-v1',
    indexVersion: mockIndexVersion,
    k: 3,
    caseCount: 0,
    createdAt: '2026-12-28',
    description: '包含有效零分、不适用、数据缺失、评分失败、未评分、待补充上下文、暂不支持多轮和执行失败。',
  },
  stateCases,
)

const refusalBatchId = 'R1-REFUSAL-001'

const refusalBatch = batch(
  {
    batchId: refusalBatchId,
    title: 'R1 预期拒答与实际拒答对照',
    datasetVersion: 'r1-refusal-v1',
    indexVersion: mockIndexVersion,
    k: 3,
    caseCount: 0,
    createdAt: '2026-12-28',
    description: '分别演示应拒题被回答、可答题被误拒，以及预期与实际一致的拒答；用于核对两种拒答口径与筛选。',
  },
  [
    makeCase({
      batchId: refusalBatchId,
      caseId: 'R-ANSWER-ANSWERED',
      scenario: 'positive',
      question: '正常可答题：检索、回答和预期一致时应如何计分？',
      groundTruth: '预期可答，实际回答；检索指标为有效题。',
      referenceChunkIds: ['A'],
      rankedChunkIds: ['A'],
      generationContext: ['QG-1 属于甲类设备。'],
      answer: 'QG-1 属于甲类设备。',
      responseStatus: 'answered',
      state: 'answered',
      retrieval: { recallAtK: valid(1), precisionAtK: valid(1 / 3) },
      generation: notRunGeneration,
    }),
    makeCase({
      batchId: refusalBatchId,
      caseId: 'R-ANSWER-REFUSED',
      scenario: 'positive',
      question: '误拒样例：可答题被实际拒答时，预期与实际分别怎么计数？',
      groundTruth: '预期可答、实际拒答；预期拒答 0，实际拒答 1，属于误拒。',
      referenceChunkIds: ['A'],
      rankedChunkIds: [],
      generationContext: null,
      answer: '资料不足，无法回答。',
      responseStatus: 'refused',
      state: 'refused',
      retrieval: { recallAtK: valid(0), precisionAtK: valid(0) },
      generation: {
        faithfulness: notRun('待补充上下文，暂不可评测', 'context_missing'),
        relevancy: notRun('自动裁判未运行'),
      },
    }),
    makeCase({
      batchId: refusalBatchId,
      caseId: 'R-REFUSAL-ANSWERED',
      scenario: 'refusal',
      question: '漏拒样例：预期无证据拒答，但模型仍然作答时怎么显示？',
      groundTruth: '预期拒答、实际作答；检索仍不适用，预期拒答 1、实际拒答 0。',
      referenceChunkIds: [],
      rankedChunkIds: [],
      generationContext: ['QG-1 属于甲类设备。'],
      answer: 'QG-1 属于甲类设备。',
      responseStatus: 'answered',
      state: 'answered',
      retrieval: {
        recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
        precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      },
      generation: notRunGeneration,
    }),
    makeCase({
      batchId: refusalBatchId,
      caseId: 'R-REFUSAL-REFUSED',
      scenario: 'refusal',
      question: '正常拒答：预期无证据拒答且实际拒答时怎么显示？',
      groundTruth: '预期拒答、实际拒答；两项检索指标均不适用，生成指标未评分。',
      referenceChunkIds: [],
      rankedChunkIds: [],
      generationContext: [],
      answer: '资料不足，无法回答。',
      responseStatus: 'refused',
      state: 'refused',
      retrieval: {
        recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
        precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      },
      generation: {
        faithfulness: notRun('待补充上下文，暂不可评测', 'context_missing'),
        relevancy: notRun('自动裁判未运行'),
      },
    }),
  ],
)

const noValidCases: EvaluationCase[] = [
  makeCase({
    batchId: noValidBatchId,
    caseId: 'N-NA',
    scenario: 'refusal',
    question: '没有证据时，检索题应计入有效题吗？',
    groundTruth: '不应计入，显示不适用。',
    referenceChunkIds: [],
    rankedChunkIds: [],
    generationContext: [],
    answer: '资料不足，无法回答。',
    responseStatus: 'refused',
    state: 'refused',
    retrieval: {
      recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
    },
    generation: {
      faithfulness: notRun('待补充上下文，暂不可评测', 'context_missing'),
      relevancy: notRun('自动裁判未运行'),
    },
  }),
  makeCase({
    batchId: noValidBatchId,
    caseId: 'N-MISS',
    scenario: 'positive',
    question: '缺少排名数据时，检索均值怎么显示？',
    groundTruth: '应显示无数据，不写成 0。',
    referenceChunkIds: ['A'],
    rankedChunkIds: null,
    generationContext: ['QG-1 属于甲类设备。'],
    answer: '缺少排名数据。',
    responseStatus: 'answered',
    state: 'answered',
    retrieval: {
      recallAtK: missing('上游未返回有序检索排名'),
      precisionAtK: missing('上游未返回有序检索排名'),
    },
    generation: notRunGeneration,
  }),
]

const noValidBatch = batch(
  {
    batchId: noValidBatchId,
    title: '无有效题演示（应显示“无数据”）',
    datasetVersion: 'r1-no-valid-v1',
    indexVersion: mockIndexVersion,
    k: 3,
    caseCount: 0,
    createdAt: '2026-12-28',
    description: '所有检索题均不适用或数据缺失，用于检查“无数据”与有效零分的区别。',
  },
  noValidCases,
)

const zeroBatch = batch(
  {
    batchId: zeroBatchId,
    title: '有效零分演示（应显示 0）',
    datasetVersion: 'r1-zero-v1',
    indexVersion: mockIndexVersion,
    k: 3,
    caseCount: 0,
    createdAt: '2026-12-28',
    description: '可答题返回空排名，检索指标为有效 0 分。',
  },
  [
    makeCase({
      batchId: zeroBatchId,
      caseId: 'Z-ZERO',
      scenario: 'positive',
      question: '有效零分批次应显示 0，还是显示无数据？',
      groundTruth: '有效零分显示 0；只有没有有效题时才显示无数据。',
      referenceChunkIds: ['A'],
      rankedChunkIds: [],
      generationContext: ['QG-1 属于甲类设备。'],
      answer: '本轮没有检索到相关片段。',
      responseStatus: 'answered',
      state: 'answered',
      retrieval: { recallAtK: valid(0), precisionAtK: valid(0) },
      generation: notRunGeneration,
    }),
  ],
)

const demo = createDemo(q1Batch)
export const sampleBatches: EvaluationBatch[] = [demo.batch, q1Batch, statesBatch, refusalBatch, noValidBatch, zeroBatch, ...exampleRounds]

function toMeta(batchItem: EvaluationBatch): BatchMeta {
  return {
    batchId: batchItem.batchId,
    title: batchItem.title,
    datasetVersion: batchItem.datasetVersion,
    indexVersion: batchItem.indexVersion,
    k: batchItem.k,
    caseCount: batchItem.caseCount,
    createdAt: batchItem.createdAt,
    description: batchItem.description,
  }
}

export const sampleQualityApi = {
  ...demo.actions,
  async listBatches(): Promise<BatchMeta[]> {
    return sampleBatches.map(toMeta)
  },
  async getBatch(batchId: string): Promise<EvaluationBatch> {
    const found = sampleBatches.find((item) => item.batchId === batchId)
    if (!found) throw new Error(`未找到批次：${batchId}`)
    return structuredClone(found)
  },
}
