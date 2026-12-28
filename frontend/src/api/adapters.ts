import type {
  BatchMeta,
  CaseState,
  EvaluationBatch,
  EvaluationCase,
  GenerationMetrics,
  KnowledgeChunk,
  MetricValue,
  RetrievalMetrics,
} from '@/domain/types'
import type {
  RawBatchMeta,
  RawBatchPayload,
  RawCaseBundle,
  RawExpected,
  RawResponse,
  RawChunkSet,
} from './types'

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

export function adaptRawBatchMeta(raw: RawBatchMeta): BatchMeta {
  return {
    batchId: raw.batch_id,
    title: raw.title,
    datasetVersion: raw.dataset_version,
    indexVersion: raw.index_version,
    k: raw.k,
    caseCount: raw.case_count,
    createdAt: raw.created_at,
    description: raw.description,
  }
}

function adaptRetrieval(
  bundle: RawCaseBundle,
  multiTurnUnsupported: boolean,
): RetrievalMetrics {
  const expected: RawExpected | null | undefined = bundle.expected
  const emptyReference = bundle.case.reference_chunk_ids.length === 0
  const emptyRanking = bundle.response.ranked_chunk_ids?.length === 0

  if (multiTurnUnsupported) {
    return {
      recallAtK: notApplicable('当前接口暂不支持多轮，单轮汇总排除', 'multi_turn_unsupported'),
      precisionAtK: notApplicable('当前接口暂不支持多轮，单轮汇总排除', 'multi_turn_unsupported'),
    }
  }
  if (emptyReference && bundle.response.status === 'refused') {
    return {
      recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
    }
  }
  if (bundle.response.ranked_chunk_ids === null) {
    return {
      recallAtK: missing('上游未返回有序检索排名'),
      precisionAtK: missing('上游未返回有序检索排名'),
    }
  }
  if (emptyRanking) {
    return {
      recallAtK: valid(0, '可答题明确返回空排名'),
      precisionAtK: valid(0, '可答题明确返回空排名'),
    }
  }
  if (expected && typeof expected.recall === 'number' && typeof expected.precision === 'number') {
    return {
      recallAtK: valid(expected.recall),
      precisionAtK: valid(expected.precision),
    }
  }
  return {
    recallAtK: notRun('缺少检索评分结果'),
    precisionAtK: notRun('缺少检索评分结果'),
  }
}

function adaptGeneration(
  bundle: RawCaseBundle,
  pendingContext: boolean,
  multiTurnUnsupported: boolean,
): GenerationMetrics {
  if (multiTurnUnsupported) {
    return {
      faithfulness: notApplicable('当前接口暂不支持多轮，生成指标不适用', 'multi_turn_unsupported'),
      relevancy: notApplicable('当前接口暂不支持多轮，生成指标不适用', 'multi_turn_unsupported'),
    }
  }
  const expected = bundle.expected
  const judgeFailed = expected?.judge_status === 'failed' || expected?.judge_status === 'error'
  const make = (value: number | null | undefined): MetricValue => {
    if (typeof value === 'number') return valid(value)
    if (judgeFailed) return scoringFailed('裁判调用失败')
    if (pendingContext) return notRun('待补充上下文，暂不可评测', 'context_missing')
    return notRun('自动裁判未运行')
  }
  return {
    faithfulness: make(expected?.faithfulness),
    relevancy: make(expected?.relevancy),
  }
}

function adaptCaseState(
  response: RawResponse,
  pendingContext: boolean,
  multiTurnUnsupported: boolean,
): CaseState {
  if (multiTurnUnsupported) return 'unsupported_multi_turn'
  if (pendingContext) return 'pending_context'
  if (response.status === 'refused') return 'refused'
  if (response.status === 'error') return 'error'
  return 'answered'
}

function adaptRawCase(bundle: RawCaseBundle, batchId: string): EvaluationCase {
  const { case: rawCase, response, expected } = bundle
  const multiTurnUnsupported = response.status === 'unsupported_multi_turn'
  const pendingContext =
    !multiTurnUnsupported &&
    (response.generation_context === null || response.generation_context.length === 0)
  const missingRanking = response.ranked_chunk_ids === null
  const scoringFailedFlag =
    expected?.judge_status === 'failed' || expected?.judge_status === 'error'
  const state = adaptCaseState(response, pendingContext, multiTurnUnsupported)
  const retrieval = adaptRetrieval(bundle, multiTurnUnsupported)
  const generation = adaptGeneration(bundle, pendingContext, multiTurnUnsupported)

  return {
    caseId: rawCase.case_id,
    batchId,
    indexVersion: rawCase.index_version,
    scenario: rawCase.scenario,
    question: rawCase.question,
    groundTruth: rawCase.ground_truth,
    referenceChunkIds: rawCase.reference_chunk_ids,
    response: {
      requestId: response.request_id,
      rankingStage: response.ranking_stage,
      rankedChunkIds: response.ranked_chunk_ids,
      generationContext: response.generation_context,
      answer: response.answer,
      status: response.status === 'unsupported_multi_turn' ? 'answered' : response.status,
      citations: response.citations,
      latencyMs: response.latency_ms ?? null,
    },
    retrieval,
    generation,
    state,
    flags: {
      pendingContext,
      multiTurnUnsupported,
      missingRanking,
      scoringFailed: scoringFailedFlag,
    },
    includeInSingleTurnSummary: !multiTurnUnsupported,
  }
}

function adaptChunks(rawChunks: RawChunkSet): KnowledgeChunk[] {
  return rawChunks.children.map((child) => ({
    id: child.id,
    text: child.text,
    source: rawChunks.source,
    indexVersion: rawChunks.index_version,
    parentId: rawChunks.parent_id,
  }))
}

export function adaptRawBatch(raw: RawBatchPayload): EvaluationBatch {
  const meta = adaptRawBatchMeta(raw)
  return {
    ...meta,
    cases: raw.cases.map((bundle) => adaptRawCase(bundle, meta.batchId)),
    chunks: adaptChunks(raw.chunks),
    sourceText: raw.source_text ?? null,
    sourceFile: raw.source_file ?? null,
  }
}

