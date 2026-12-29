import { formatFraction } from './metrics'
import type { EvaluationCase } from './types'

export interface RankedRow {
  rank: number
  id: string
  hit: boolean
  duplicate: boolean
}

export interface RetrievalEvidence {
  available: boolean
  referenceIds: string[]
  topKIds: string[] | null
  hitIds: string[]
  missedIds: string[]
  duplicateIds: string[]
  rankedRows: RankedRow[]
  hits: number
  k: number
  recallFraction: string
  precisionFraction: string
}

function uniqueInOrder(ids: string[]): string[] {
  const seen = new Set<string>()
  return ids.filter((id) => {
    if (seen.has(id)) return false
    seen.add(id)
    return true
  })
}

export function buildRetrievalEvidence(item: EvaluationCase, k: number): RetrievalEvidence {
  const referenceIds = uniqueInOrder(item.referenceChunkIds)
  const ranked = item.response.rankedChunkIds
  const available = ranked !== null
  const topKIds = ranked === null ? null : uniqueInOrder(ranked.slice(0, k))
  const hitIds = topKIds === null ? [] : referenceIds.filter((id) => topKIds.includes(id))
  const missedIds = topKIds === null ? referenceIds : referenceIds.filter((id) => !topKIds.includes(id))
  const seen = new Set<string>()
  const rankedRows: RankedRow[] =
    ranked === null
      ? []
      : ranked.map((id, index) => {
          const inTopK = index < k
          const duplicate = inTopK && seen.has(id)
          if (inTopK) seen.add(id)
          return {
            rank: index + 1,
            id,
            hit: inTopK && !duplicate && referenceIds.includes(id),
            duplicate,
          }
        })
  const duplicateIds = uniqueInOrder(rankedRows.filter((row) => row.duplicate).map((row) => row.id))
  const hits = hitIds.length
  return {
    available,
    referenceIds,
    topKIds,
    hitIds,
    missedIds,
    duplicateIds,
    rankedRows,
    hits,
    k,
    recallFraction: available && referenceIds.length > 0 ? formatFraction(hits, referenceIds.length) : '—',
    precisionFraction: available && referenceIds.length > 0 ? formatFraction(hits, k) : '—',
  }
}
