import type { QualityApi, RawBatchMeta, RawBatchPayload } from './types'
import { adaptRawBatch, adaptRawBatchMeta } from './adapters'
import { adaptHistory, adaptReview, type RawHistory, type RawReview } from './judgment'

export const HTTP_API_PATHS = {
  batches: '/api/v1/evaluation/batches',
  batch: (id: string) => `/api/v1/evaluation/batches/${encodeURIComponent(id)}`,
}
const run = (id: string) => '/runs/' + encodeURIComponent(id)
const conflicts: Record<string, string> = {
  stale_revision: '评分版本已更新，请刷新明细后重试。',
  only_final_failures: '没有可重跑的最终失败题。成功、跳过及待核验题不可重跑。',
  run_in_progress: '批次运行中，请稍后刷新。',
  configuration_changed: '运行配置已改变，请核对原配置后再重跑。',
  operation_id_conflict: '重跑请求编号冲突，请刷新批次。',
}

interface RawRun {
  processed: number; total: number; failed: number
  cases: { case_id: string; status: string }[]
}

export class RetryRejected extends Error {}

export class RunBlocked extends Error {
  constructor(public checks: string[]) {
    super(checks.length
      ? '存在待核验请求（' + checks.join('、') + '），请核实上游回执后刷新。'
      : conflicts.run_in_progress)
  }
}

export function createHttpQualityApi(baseUrl = ''): QualityApi {
  const root = baseUrl.replace(/\/$/, '')
  async function json<T>(path: string, body?: object): Promise<T> {
    const response = await fetch(root + path, body ? {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    } : { headers: { Accept: 'application/json' } })
    if (!response.ok) {
      const detail = (await response.json().catch(() => ({}))).detail
      if (response.status === 409 && path.startsWith(HTTP_API_PATHS.batches)) {
        const id = decodeURIComponent(path.split('/').pop()!)
        const state = await progress(id).catch(() => null)
        if (!state) throw new Error('批次运行中或存在待核验请求，请刷新后重试。')
        throw new RunBlocked(state.checks)
      }
      const message = conflicts[detail] ?? (response.status === 409
        ? path === '/reviews' ? conflicts.stale_revision : conflicts.only_final_failures
        : 'HTTP ' + response.status + ' · ' + path)
      if (body && path.endsWith('/retry') && [404, 409, 422].includes(response.status)) {
        throw new RetryRejected(message)
      }
      throw new Error(message)
    }
    return response.json()
  }

  async function progress(id: string) {
    const state = await json<RawRun>(run(id))
    return {
      processed: state.processed, total: state.total, failed: state.failed,
      checks: state.cases.filter(c => c.status === 'pending_check').map(c => c.case_id),
    }
  }
  return {
    progress,
    async listBatches() {
      const data = await json<{ items: RawBatchMeta[] }>(HTTP_API_PATHS.batches)
      return data.items.map(adaptRawBatchMeta)
    },
    async getBatch(id) {
      return adaptRawBatch(await json<RawBatchPayload>(HTTP_API_PATHS.batch(id)))
    },
    async history(id, caseId) {
      return adaptHistory(await json<RawHistory>(run(id) + '/cases/' + encodeURIComponent(caseId)))
    },
    async reviews(scoreId) {
      const data = await json<{ items: RawReview[] }>('/reviews?score_id=' + scoreId)
      return data.items.map(adaptReview)
    },
    async review({ scoreId, revision, conclusion, note }) {
      return adaptReview(await json<RawReview>('/reviews', { score_id: scoreId, revision, conclusion, note }))
    },
    async retry(id, operationId) {
      const data = await json<{ groups: Record<string, number> }>(run(id) + '/retry', {
        operation_id: operationId,
      })
      return data.groups
    },
  }
}
