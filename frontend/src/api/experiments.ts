import type { Change } from '@/domain/experiments'
import { metrics } from '@/domain/experiments'
import type { EvaluationBatch, MetricKey } from '@/domain/types'
import type { QualityApi } from './types'

export async function loadRounds(api: QualityApi, sample: boolean) {
  const batches = (await api.listBatches()).filter(b => !sample || b.batchId.startsWith('R3-'))
    .sort((a,b) => Date.parse(a.createdAt) - Date.parse(b.createdAt))
  const rounds: EvaluationBatch[] = []
  const unavailable: string[] = []
  for (let i = 0; i < batches.length; i += 4) {
    await Promise.all(batches.slice(i, i+4).map(async (b, j) => {
      try { rounds[i+j] = await api.getBatch(b.batchId) }
      catch { unavailable.push(b.batchId) }
    }))
  }
  return { rounds: rounds.filter(Boolean), unavailable }
}

interface RawRetest {
  run_id: string
  cases: { case_id: string; scores: Record<string, { status: string; value: number | null }> }[]
}
export interface Retest { id: string; changes: (Change & { score: number | null; verdict: string })[] }

export function readRetest(raw: RawRetest, changes: Change[]): Retest {
  if (!raw.run_id || !Array.isArray(raw.cases)) throw Error('复测结果不完整，请核对服务返回。')
  const lookup = new Map(raw.cases.map(c => [c.case_id, c]))
  return { id: raw.run_id, changes: changes.map(c => {
    const wire = metrics.find(m => m.key === c.key)!.wire
    const result = lookup.get(c.id)?.scores?.[wire]
    const score = result?.status === 'valid' && typeof result.value === 'number' &&
      result.value >= 0 && result.value <= 1 ? result.value : null
    const verdict = score === null ? '不可比' : score >= c.before ? '已恢复' : '仍退步'
    return { ...c, score, verdict }
  }) }
}

let sequence = 0
export async function retest(sample: boolean, base: string, experiment: string, changes: Change[], filter: MetricKey | 'all') {
  if (!changes.length) throw Error('当前没有可复测的退步题。')
  if (sample) {
    const cases = new Map<string, RawRetest['cases'][number]>()
    for (const change of changes) {
      const row: RawRetest['cases'][number] = cases.get(change.id) ?? { case_id: change.id, scores: {} }
      const wire = metrics.find(m => m.key === change.key)!.wire
      row.scores[wire] = change.id === 'Q05' ? { status: 'missing', value: null }
        : { status: 'valid', value: change.id === 'Q02' ? change.after : change.before }
      cases.set(change.id, row)
    }
    return readRetest({ run_id: 'DEMO-RT-' + (++sequence), cases: [...cases.values()] }, changes)
  }
  // This optional R3 operation is separate from R2's retry of final failures.
  const root = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
  const response = await fetch(root + '/experiments/retests', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ baseline_run_id: base, experiment_run_id: experiment,
      metric: metrics.find(m => m.key === filter)?.wire ?? 'all',
      case_ids: [...new Set(changes.map(c => c.id))], operation_id: crypto.randomUUID() }),
  })
  if ([404,405].includes(response.status)) throw Error('当前后端尚未开放退步复测。可切换至离线样例演示。')
  if (!response.ok) throw Error('复测未完成，HTTP ' + response.status)
  let result = await response.json()
  if (response.status === 202 && result.run_id) {
    const id = result.run_id
    for (let i = 0; i < 60; i++) {
      const res = await fetch(root + '/runs/' + encodeURIComponent(id))
      if (!res.ok) throw Error('复测状态读取失败，请查询运行 ' + id)
      result = await res.json()
      if (result.status === 'completed') return readRetest(result, changes)
      await new Promise(resolve => setTimeout(resolve, 1000))
    }
    throw Error('复测尚未完成，请稍后查看运行 ' + id)
  }
  return readRetest(result, changes)
}
