import type { Change } from '@/domain/experiments'
import { metrics } from '@/domain/experiments'
import type { EvaluationBatch, MetricKey } from '@/domain/types'
import { experimentRoot } from './snapshot'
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
export interface Retest { id: string; changes: (Change & { score: number | null; verdict: string; detail?: string })[] }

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
export async function retest(sample: boolean, base: string, experiment: string, changes: Change[], filter: MetricKey | 'all', snapshotId?: string): Promise<Retest> {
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
  if (!snapshotId) throw Error('请先绑定实验快照。')
  const metric = metrics.find(m => m.key === filter)?.wire ?? 'all'
  const selection = { baseline_run_id: base, experiment_run_id: experiment, experiment_id: snapshotId,
    metric, case_ids: [...new Set(changes.map(c => c.id))] }
  const key = JSON.stringify(selection)
  // After a lost receipt, reuse the same operation. Once accepted, only retry polling.
  const pending = inFlight.get(key) ?? { operation_id: crypto.randomUUID() }
  inFlight.set(key, pending)
  if (!pending.run_id) {
    const response = await fetch(experimentRoot + '/retests', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...selection, operation_id: pending.operation_id }),
    })
    if ([404, 405].includes(response.status)) throw Error('当前后端尚未开放退步复测或快照不存在。')
    if (!response.ok) throw Error('复测未完成，HTTP ' + response.status)
    const receipt = await response.json()
    if (!receipt.run_id || receipt.experiment_id !== snapshotId) throw Error('复测回执与实验不一致。')
    pending.run_id = receipt.run_id
  }
  const id = pending.run_id!
  for (let i = 0; i < 60; i++) {
    const res = await fetch(experimentRoot + '/retests/' + encodeURIComponent(id))
    if (!res.ok) throw Error('读取复测失败，再次点击可继续查询运行 ' + id)
    const result = await res.json()
    if (result.run_id !== id || result.experiment_id !== snapshotId) throw Error('复测结果与实验不一致。')
    if (result.status === 'completed') {
      const parsed = readResults(id, result.items, changes)
      inFlight.delete(key)
      return parsed
    }
    await new Promise(resolve => setTimeout(resolve, 1000))
  }
  throw Error('复测尚未完成，再次点击可继续查询运行 ' + id)
}

const inFlight = new Map<string, { operation_id: string; run_id?: string }>()
const verdicts = { recovered: '已恢复', still_regressed: '仍退步', incomparable: '不可比' }
const reasons: Record<string, string> = {
  configuration_conflict: '配置冲突', unconfirmed_top_k: '生效 top-k 未核实',
  missing_attempt: '缺少尝试记录', missing_receipt: '缺少回执', missing_score: '缺少有效分数',
}
interface Item {
  case_id: string
  metric: string
  retest: number | null
  verdict: keyof typeof verdicts
  reason: string | null
  conflicts: string[]
}
function readResults(id: string, items: Item[], changes: Change[]): Retest {
  if (!Array.isArray(items)) throw Error('缺少复测判定。')
  const lookup = new Map(items.map(item => [JSON.stringify([item.case_id, item.metric]), item]))
  return { id, changes: changes.map(change => {
    const wire = metrics.find(m => m.key === change.key)!.wire
    const row = lookup.get(JSON.stringify([change.id, wire]))
    if (!row || !Object.hasOwn(verdicts, row.verdict)) throw Error('缺少题目或指标的复测判定。')
    const reason = row.reason ? reasons[row.reason] ?? row.reason : ''
    return { ...change, score: row.retest, verdict: verdicts[row.verdict],
      detail: [reason, ...(row.conflicts ?? [])].filter(Boolean).join(' · ') }
  }) }
}
