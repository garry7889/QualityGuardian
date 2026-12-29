import type { BatchMeta, EvaluationBatch } from '@/domain/types'
import type { QualityApi, RawBatchMeta, RawBatchPayload } from './types'
import { adaptRawBatch, adaptRawBatchMeta } from './adapters'

interface RawBatchListResponse {
  items: RawBatchMeta[]
}

function createHttpQualityApi(baseUrl = ''): QualityApi {
  const root = baseUrl.replace(/\/$/, '')

  async function getJson<T>(path: string): Promise<T> {
    const response = await fetch(`${root}${path}`, {
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}：${path}`)
    }
    return (await response.json()) as T
  }

  return {
    async listBatches(): Promise<BatchMeta[]> {
      const data = await getJson<RawBatchListResponse>('/api/v1/evaluation/batches')
      return data.items.map(adaptRawBatchMeta)
    },
    async getBatch(batchId: string): Promise<EvaluationBatch> {
      const raw = await getJson<RawBatchPayload>(
        `/api/v1/evaluation/batches/${encodeURIComponent(batchId)}`,
      )
      return adaptRawBatch(raw)
    },
  }
}

export { createHttpQualityApi }

// Confirmed R1 dashboard endpoints in docs/development/contract.md.
// The backend contract is intentionally isolated here; components never read
// upstream snake_case fields.
export const HTTP_API_PATHS = {
  batches: '/api/v1/evaluation/batches',
  batch: (batchId: string) => `/api/v1/evaluation/batches/${encodeURIComponent(batchId)}`,
}
