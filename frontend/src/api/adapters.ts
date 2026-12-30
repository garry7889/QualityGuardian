import type {
  BatchMeta,
  CaseState,
  EvaluationBatch,
  EvaluationCase,
  KnowledgeChunk,
  MetricKey,
  MetricValue,
  RetrievalMetrics,
} from '@/domain/types'
import type {
  RawBatchMeta,
  RawBatchPayload,
  RawCaseBundle,
  RawChunkSet,
  RawExpected,
  RawResponse,
  RawScore,
  RawScores,
} from './types'

import { causes, type Cause } from '@/domain/experiments'
import { adaptJudgment } from './judgment'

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
    settings: {
      requested: raw.config?.requested_top_k, topKConflict: raw.config?.conflicts?.includes('top_k'),
      timeout: raw.config?.policy?.timeout, concurrency: raw.config?.policy?.concurrency,
      retries: raw.config?.policy?.retries, idempotent: raw.config?.policy?.idempotent,
      judge: raw.config?.judge_status === 'enabled' ? true : raw.config?.judge_status === 'not_run' ? false : undefined,
      topK: typeof raw.config?.top_k === 'number' ? raw.config.top_k : undefined,
      chunkSize: typeof raw.config?.chunk_size === 'number' ? raw.config.chunk_size : undefined,
      rerank: typeof raw.config?.rerank === 'boolean' ? raw.config.rerank : undefined,
      stage: raw.config?.ranking_stage ?? raw.ranking_stage,
      multiFactor: raw.multi_factor_warning, observation: raw.cross_granularity,
    },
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

function rawReasonLabel(reason: string): string {
  return (
    {
      judge_disabled: '自动裁判未运行',
      context_missing: '待补充上下文，暂不可评测',
      expected_refusal: '预期无证据拒答',
      multi_turn_unsupported: '当前接口暂不支持多轮',
    }[reason] ?? reason
  )
}

function mapRawScore(raw: RawScore, key: MetricKey): MetricValue {
  const rawReason = raw.reason ?? ''
  const reason = rawReasonLabel(rawReason)
  const isFaithfulness = key === 'faithfulness'
  const transition: MetricValue['transition'] =
    rawReason === 'multi_turn_unsupported'
      ? 'multi_turn_unsupported'
      : rawReason === 'context_missing' && isFaithfulness
        ? 'context_missing'
        : undefined

  if (raw.status === 'valid') {
    return typeof raw.value === 'number'
      ? valid(raw.value, reason || undefined)
      : missing('有效分值为空')
  }
  if (raw.status === 'not_applicable') {
    return notApplicable(reason || '不适用', transition)
  }
  if (raw.status === 'missing') {
    return missing(reason || '数据缺失')
  }
  if (raw.status === 'failed') {
    return { ...scoringFailed(reason || '评分失败'), transition }
  }
  return notRun(reason || '未评分', transition)
}

function adaptRetrievalFallback(
  bundle: RawCaseBundle,
  expectedRefusal: boolean | null,
  state: CaseState,
): RetrievalMetrics {
  if (state === 'unsupported_multi_turn') {
    return {
      recallAtK: notApplicable('当前接口暂不支持多轮，单轮汇总排除', 'multi_turn_unsupported'),
      precisionAtK: notApplicable('当前接口暂不支持多轮，单轮汇总排除', 'multi_turn_unsupported'),
    }
  }
  if (state === 'error') {
    return {
      recallAtK: scoringFailed('执行失败，未能完成检索评分'),
      precisionAtK: scoringFailed('执行失败，未能完成检索评分'),
    }
  }
  if (expectedRefusal === null) {
    return {
      recallAtK: missing('缺少预期回答意图，不能推断检索适用性'),
      precisionAtK: missing('缺少预期回答意图，不能推断检索适用性'),
    }
  }
  if (expectedRefusal === true) {
    return {
      recallAtK: notApplicable('预期无证据拒答，检索指标不适用'),
      precisionAtK: notApplicable('预期无证据拒答，检索指标不适用'),
    }
  }
  const ranked = bundle.response.ranked_chunk_ids
  if (ranked === null) {
    return {
      recallAtK: missing('上游未返回有序检索排名'),
      precisionAtK: missing('上游未返回有序检索排名'),
    }
  }
  if (ranked.length === 0) {
    return {
      recallAtK: valid(0, '可答题明确返回空排名'),
      precisionAtK: valid(0, '可答题明确返回空排名'),
    }
  }
  const expected: RawExpected | null | undefined = bundle.expected
  if (expected && typeof expected.recall === 'number' && typeof expected.precision === 'number') {
    return {
      recallAtK: valid(expected.recall),
      precisionAtK: valid(expected.precision),
    }
  }
  return {
    recallAtK: missing('缺少检索评分结果'),
    precisionAtK: missing('缺少检索评分结果'),
  }
}

function adaptGenerationFallback(
  bundle: RawCaseBundle,
  pendingContext: boolean,
  state: CaseState,
): {
  faithfulness: MetricValue
  relevancy: MetricValue
} {
  const expected = bundle.expected
  const judgeFailed = expected?.judge_status === 'failed' || expected?.judge_status === 'error'
  const make = (value: number | null | undefined, metric: 'faithfulness' | 'relevancy'): MetricValue => {
    if (typeof value === 'number') return valid(value)
    if (judgeFailed) return scoringFailed('裁判调用失败')
    if (pendingContext && metric === 'faithfulness') {
      return notRun('待补充上下文，暂不可评测', 'context_missing')
    }
    return notRun('自动裁判未运行')
  }
  // If the response itself failed, no metric can be scored; keep both as unscored.
  if (state === 'error') {
    return {
      faithfulness: notRun('问答执行失败，裁判未运行'),
      relevancy: notRun('问答执行失败，裁判未运行'),
    }
  }
  return {
    faithfulness: make(expected?.faithfulness, 'faithfulness'),
    relevancy: make(expected?.relevancy, 'relevancy'),
  }
}

function adaptScores(
  scores: RawScores | null | undefined,
  fallbackRetrieval: () => RetrievalMetrics,
  fallbackGeneration: () => { faithfulness: MetricValue; relevancy: MetricValue },
): {
  retrieval: RetrievalMetrics
  generation: { faithfulness: MetricValue; relevancy: MetricValue }
} {
  if (!scores) {
    return { retrieval: fallbackRetrieval(), generation: fallbackGeneration() }
  }
  return {
    retrieval: {
      recallAtK: mapRawScore(scores.recall, 'recallAtK'),
      precisionAtK: mapRawScore(scores.precision, 'precisionAtK'),
    },
    generation: {
      faithfulness: mapRawScore(scores.faithfulness, 'faithfulness'),
      relevancy: mapRawScore(scores.relevancy, 'relevancy'),
    },
  }
}

function adaptCaseState(
  response: RawResponse,
  executionError: string | null,
  multiTurnUnsupported: boolean,
): CaseState {
  if (multiTurnUnsupported) return 'unsupported_multi_turn'
  if (executionError || response.status === 'error') return 'error'
  if (response.status === 'refused') return 'refused'
  return 'answered'
}

function adaptRawCase(bundle: RawCaseBundle, batchId: string): EvaluationCase {
  const { case: rawCase, response, expected, scores } = bundle
  const expectedRefusal =
    typeof rawCase.scenario === 'string' && rawCase.scenario.length > 0
      ? rawCase.scenario === 'refusal'
      : null
  const multiTurnUnsupported =
    response.status === 'unsupported_multi_turn' || bundle.error === 'multi_turn_unsupported'
  const executionError = bundle.error ?? null
  const state = adaptCaseState(response, executionError, multiTurnUnsupported)
  const failed = state === 'error'

  let dataWarning: string | null = null
  if (expectedRefusal === null) {
    dataWarning = 'missing_scenario'
  } else if (expectedRefusal && rawCase.reference_chunk_ids.length > 0) {
    dataWarning = 'refusal_with_references'
  } else if (!expectedRefusal && rawCase.reference_chunk_ids.length === 0) {
    dataWarning = 'answerable_without_references'
  }

  const pendingContext =
    !multiTurnUnsupported &&
    !failed &&
    (response.generation_context === null ||
      response.generation_context.length === 0 ||
      scores?.faithfulness?.reason === 'context_missing')

  const fallbackRetrieval = (): RetrievalMetrics =>
    adaptRetrievalFallback(bundle, expectedRefusal, state)
  const fallbackGeneration = () => adaptGenerationFallback(bundle, pendingContext, state)
  const mapped = adaptScores(scores, fallbackRetrieval, fallbackGeneration)
  const modelValues = [
    mapped.retrieval.recallAtK,
    mapped.retrieval.precisionAtK,
    mapped.generation.faithfulness,
    mapped.generation.relevancy,
  ]
  const scoringFailedFlag = modelValues.some((value) => value.status === 'scoring_failed')
  const missingRanking =
    mapped.retrieval.recallAtK.status === 'missing' ||
    mapped.retrieval.precisionAtK.status === 'missing'
  const actualRefusal = response.status === 'refused'

  return {
    anchor: rawCase.source_anchor,
    historyKey: JSON.stringify(rawCase.history ?? []),
    attribution: bundle.attribution && Object.hasOwn(causes, bundle.attribution)
      ? bundle.attribution as Cause : undefined,
    judgment: adaptJudgment(bundle),
    business: bundle.business,
    finalFailed: bundle.status === 'failed',
    attemptId: bundle.attempt_id,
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
      status: response.status,
      citations: response.citations,
      latencyMs: response.latency_ms ?? null,
    },
    retrieval: mapped.retrieval,
    generation: mapped.generation,
    state,
    expectedRefusal,
    actualRefusal,
    executionError,
    dataWarning,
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
    source: child.source ?? rawChunks.source,
    indexVersion: rawChunks.index_version,
    parentId: child.parent_id ?? rawChunks.parent_id,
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
