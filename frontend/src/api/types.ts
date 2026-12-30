import type { Attempt, Opinion, Review, RunProgress } from '@/domain/judgment'
import type { RawJudgment } from './judgment'
import type { BatchMeta, BusinessObservation, EvaluationBatch } from '@/domain/types'

export interface QualityApi {
  history(batchId: string, caseId: string): Promise<Attempt[]>
  reviews(scoreId: number): Promise<Review[]>
  review(opinion: Opinion): Promise<Review>
  retry(batchId: string, operationId: string): Promise<Record<string, number>>
  progress(batchId: string): Promise<RunProgress>
  listBatches(): Promise<BatchMeta[]>
  getBatch(batchId: string): Promise<EvaluationBatch>
}

export interface RawCase {
  history?: unknown[]
  source_anchor?: string
  case_id: string
  index_version: string
  scenario: string
  question: string
  ground_truth: string
  reference_chunk_ids: string[]
}

export interface RawResponse {
  case_id: string
  request_id: string
  index_version: string
  ranking_stage: string
  ranked_chunk_ids: string[] | null
  generation_context: string[] | null
  answer: string
  status: 'answered' | 'refused' | 'error' | 'unsupported_multi_turn'
  citations: string[]
  latency_ms?: number | null
}

export interface RawExpected {
  case_id: string
  k: number
  recall: number | null
  precision: number | null
  faithfulness: number | null
  relevancy: number | null
  judge_status: 'not_run' | 'completed' | 'failed' | string
}

export type RawScoreStatus = 'valid' | 'not_applicable' | 'missing' | 'failed' | 'not_run'

export interface RawScore {
  status: RawScoreStatus
  value: number | null
  reason?: string | null
}

export interface RawScores {
  recall: RawScore
  precision: RawScore
  faithfulness: RawScore
  relevancy: RawScore
}

export interface RawChunkSet {
  index_version: string
  source: string
  parent_id?: string
  children: Array<{ id: string; text: string; source?: string; parent_id?: string }>
}

export interface RawCaseBundle extends RawJudgment {
  attempt_id?: string
  attribution?: string
  case: RawCase
  response: RawResponse
  business?: BusinessObservation | null
  expected?: RawExpected | null
  scores?: RawScores | null
  status?: string | null
  error?: string | null
}

export interface RawBatchMeta {
  config?: {
    judge_status?: string; top_k?: number; chunk_size?: number; rerank?: boolean
    requested_top_k?: number; conflicts?: string[]; ranking_stage?: string
    policy?: { timeout?: number; concurrency?: number; retries?: number; idempotent?: boolean }
  }
  multi_factor_warning?: boolean
  cross_granularity?: boolean
  batch_id: string
  title: string
  dataset_version: string
  index_version: string
  ranking_stage?: string
  k: number
  case_count: number
  created_at: string
  description?: string
}

export interface RawBatchPayload extends RawBatchMeta {
  cases: RawCaseBundle[]
  chunks: RawChunkSet
  source_text?: string | null
  source_file?: string | null
}
