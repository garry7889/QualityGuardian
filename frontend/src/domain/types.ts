export type MetricStatus =
  | 'valid'
  | 'not_applicable'
  | 'missing'
  | 'scoring_failed'
  | 'not_run'

export type MetricTransition = 'context_missing' | 'multi_turn_unsupported'

export type MetricGroup = 'retrieval' | 'generation'

export type MetricKey =
  | 'recallAtK'
  | 'precisionAtK'
  | 'faithfulness'
  | 'relevancy'

export type ResponseStatus = 'answered' | 'refused' | 'error' | 'unsupported_multi_turn'

export type CaseState = 'answered' | 'refused' | 'error' | 'unsupported_multi_turn'

export interface MetricValue {
  status: MetricStatus
  value: number | null
  reason?: string
  transition?: MetricTransition
}

export interface RetrievalMetrics {
  recallAtK: MetricValue
  precisionAtK: MetricValue
}

export interface GenerationMetrics {
  faithfulness: MetricValue
  relevancy: MetricValue
}

export interface KnowledgeChunk {
  id: string
  text: string
  source: string
  indexVersion: string
  parentId?: string
}

export interface ResponseRecord {
  requestId: string
  rankingStage: string
  rankedChunkIds: string[] | null
  generationContext: string[] | null
  answer: string
  status: ResponseStatus
  citations: string[]
  latencyMs?: number | null
}

export interface CaseFlags {
  pendingContext: boolean
  multiTurnUnsupported: boolean
  missingRanking: boolean
  scoringFailed: boolean
}

export interface BusinessObservation {
  adapter: 'qa' | 'mock'
  revision: number
  first_ms: number | null
  latency_ms: number | null
  correct: boolean | null
  citation_status: 'mapped' | 'unmapped' | 'missing_record' | 'empty'
  pairs: number
  supported: number
  invalid: number
}

export interface EvaluationCase {
  attemptId?: string
  attribution?: import('./experiments').Cause
  anchor?: string
  historyKey?: string
  judgment?: import('./judgment').Judgment
  finalFailed?: boolean
  business?: BusinessObservation | null
  caseId: string
  batchId: string
  indexVersion: string
  scenario: string
  question: string
  groundTruth: string
  referenceChunkIds: string[]
  response: ResponseRecord
  retrieval: RetrievalMetrics
  generation: GenerationMetrics
  state: CaseState
  expectedRefusal: boolean | null
  actualRefusal: boolean
  executionError: string | null
  dataWarning: string | null
  flags: CaseFlags
  includeInSingleTurnSummary: boolean
}

export interface BatchMeta {
  settings?: import('./experiments').Settings
  batchId: string
  title: string
  datasetVersion: string
  indexVersion: string
  k: number
  caseCount: number
  createdAt: string
  description?: string
}

export interface EvaluationBatch extends BatchMeta {
  cases: EvaluationCase[]
  chunks: KnowledgeChunk[]
  sourceText: string | null
  sourceFile: string | null
}

export interface CaseFilters {
  quality?: string
  scenario: string
  status: string
  refusal: string
  context: string
  query: string
}

export interface MetricSummary {
  key: MetricKey
  label: string
  group: MetricGroup
  average: number | null
  valueLabel: string
  meanKind:
    | 'value'
    | 'no_data'
    | 'not_run'
    | 'pending_context'
    | 'not_applicable'
    | 'missing'
    | 'scoring_failed'
  validCount: number
  zeroCount: number
  notApplicableCount: number
  missingCount: number
  scoringFailedCount: number
  notRunCount: number
  pendingContextCount: number
  totalCount: number
}

export interface BatchSummary {
  totalCases: number
  includedCases: number
  excludedCases: number
  expectedRefusalCases: number
  actualRefusalCases: number
  /** Compatibility alias for R1 QA H03/H08; equals actualRefusalCases. */
  refusedCases: number
  refusalMismatchCases: number
  pendingContextCases: number
  dataAnomalyCases: number
  metrics: MetricSummary[]
  retrieval: {
    recallAtK: MetricSummary
    precisionAtK: MetricSummary
    validCaseCount: number
    hasValid: boolean
  }
  generation: {
    faithfulness: MetricSummary
    relevancy: MetricSummary
  }
}
