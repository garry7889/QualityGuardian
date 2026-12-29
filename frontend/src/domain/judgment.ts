export interface ScoreRef { scoreId: number; revision: number }
export interface Opinion extends ScoreRef { conclusion: string; note: string }
export interface Review extends Opinion { reviewId: number; createdAt?: string }
export interface Attempt {
  group: number
  sequence: number
  status: string
  duration: number | null
  error?: string
  resolution?: string
  requestId: string
}
export interface Judgment {
  refs: Record<string, ScoreRef>
  facts: { statement: string; supported: boolean; contextIndex: number | null; quote: string | null }[]
  faithfulness?: string
  relevancy?: string
  ragas?: {
    status: string
    value: number | null
    custom: number | null
    delta: number | null
    version?: string
    exclusion?: string
  }
}
export interface RunProgress {
  processed: number
  total: number
  failed: number
  checks: string[]
}
