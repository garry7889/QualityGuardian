import type { Attempt, Judgment, Review } from '@/domain/judgment'

interface Verdict {
  reason?: string
  error?: string
  facts?: { statement: string; supported: boolean; context_index: number | null; quote: string | null }[]
}
export interface RawJudgment {
  score_refs?: Record<string, { score_id: number; revision: number }>
  judge?: { faithfulness?: Verdict; relevancy?: Verdict }
  ragas?: Judgment['ragas']
}
export function adaptJudgment(row: RawJudgment): Judgment {
  const { faithfulness, relevancy } = row.judge ?? {}
  const tool = row.ragas
  const paired = tool?.status === 'valid' && tool.value != null && tool.custom != null
  return {
    refs: Object.fromEntries(Object.entries(row.score_refs ?? {}).map(([key, ref]) =>
      [key, { scoreId: ref.score_id, revision: ref.revision }])),
    faithfulness: faithfulness?.error || faithfulness?.reason,
    relevancy: relevancy?.error || relevancy?.reason,
    facts: (faithfulness?.facts ?? []).map(f => ({
      statement: f.statement, supported: f.supported, contextIndex: f.context_index, quote: f.quote,
    })),
    ragas: tool && {
      status: tool.status, version: tool.version, exclusion: tool.exclusion,
      custom: tool.custom, value: tool.status === 'valid' ? tool.value : null,
      delta: paired ? tool.delta : null,
    },
  }
}

export interface RawReview {
  score_id: number; revision: number; review_id: number
  conclusion: string; note: string; created_at?: string
}
export function adaptReview(r: RawReview): Review {
  return { scoreId: r.score_id, reviewId: r.review_id, revision: r.revision,
    conclusion: r.conclusion, note: r.note, createdAt: r.created_at }
}

export interface RawHistory {
  status: string
  attempts: {
    group_no: number; sequence: number; request_id: string; error?: string
    started_at: string; finished_at?: string
    response?: { status?: string; latency_ms?: number }
    resolution?: { decision: string; response?: { status?: string } }
  }[]
}
export function adaptHistory(row: RawHistory): Attempt[] {
  return row.attempts.map((a, i) => {
    const elapsed = a.finished_at ? Date.parse(a.finished_at) - Date.parse(a.started_at) : NaN
    const last = i === row.attempts.length - 1
    const status = a.resolution?.response?.status ?? (a.error ? 'failed' : a.response?.status)
    return {
      group: a.group_no, sequence: a.sequence, requestId: a.request_id,
      status: last && row.status !== 'succeeded' ? row.status : status ?? 'succeeded',
      duration: Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : a.response?.latency_ms ?? null,
      error: a.error, resolution: a.resolution?.decision,
    }
  })
}
