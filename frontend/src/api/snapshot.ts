import type { BatchMeta } from '@/domain/types'
import { causes, metrics, type Cause, type Comparison, type ComparisonRow } from '@/domain/experiments'

export const experimentRoot = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '') + '/experiments'
const scene = (scenario: string) => scenario === 'single_hop' ? 'direct' : scenario
type Wire = typeof metrics[number]['wire']
interface Round {
  run_id: string
  created_at: string
  dataset_version_id: string
  index_version: string
  total: number
  failed: number
  config: {
    judge_status?: string
    k: number; requested_top_k: number; top_k: number | null; chunk_size: number | null
    rerank: boolean | null; ranking_stage: string; policy?: { timeout?: number }
  }
  metrics: Record<Wire, { mean: number | null; valid: number }>
}
interface Snapshot {
  experiment_id: string
  scenario: string
  baseline: Round
  experiment: Round
  common_k: number
  trace?: { case_id: string; baseline: { attempt_id: string } | null; experiment: { attempt_id: string } | null }[]
  other_changes?: string[]
  changed_factors: string[]
  warnings: string[]
  limits: string[]
  conclusion: string
  metrics: Record<Wire, {
    baseline: number | null; experiment: number | null; delta: number | null; count: number
    cases: { case_id: string; baseline: number; experiment: number; delta: number
      attribution: Cause; baseline_attribution: Cause }[]
    exclusions: { case_id: string; reasons: Record<string, string> }[]
  }>
}

const names: Record<string, string> = {
  top_k: 'top-k', chunk_size: '分块大小', rerank: '重排序',
  baseline: '基线', experiment: '实验', alignment: '对齐',
  missing_case: '缺题', multi_turn_unsupported: '多轮单列', execution_failed: '执行失败',
  index_version_mismatch: '索引版本冲突', case_changed: '题目、场景或标注变化',
  anchor_unaligned: '原文锚点未对齐', missing_ranking: '排名缺失', context_missing: '缺少生成上下文',
  judge_disabled: '裁判未启用', judge_failed: '裁判失败', expected_no_evidence: '预期无证据',
  no_facts: '无可核查事实', missing_score_value: '缺分', missing: '数据缺失',
  not_applicable: '不适用', failed: '评分失败', not_run: '未执行', invalid_score: '分数无效',
}
function meta(r: Round): BatchMeta {
  const c = r.config
  return { batchId: r.run_id, title: r.dataset_version_id, datasetVersion: r.dataset_version_id,
    indexVersion: r.index_version, createdAt: r.created_at, k: c.k, caseCount: r.total,
    settings: { judge: c.judge_status === 'enabled' ? true : c.judge_status === 'not_run' ? false : undefined,
      topK: c.top_k ?? undefined, requested: c.requested_top_k, chunkSize: c.chunk_size ?? undefined,
      rerank: c.rerank ?? undefined, stage: c.ranking_stage, timeout: c.policy?.timeout } }
}

export async function loadTrends(scenario: string) {
  const res = await fetch(experimentRoot + '/trends?scenario=' + encodeURIComponent(scene(scenario)))
  if (!res.ok) throw Error('无法读取趋势')
  const { items }: { items: Round[] } = await res.json()
  return {
    rounds: items.map(meta),
    points: items.map(r => ({ id: r.run_id, failed: r.failed, metrics: metrics.map(({ key, label, wire }) => ({
      key, label: label.replace('@k', '@' + r.config.k), average: r.metrics[wire].mean, validCount: r.metrics[wire].valid,
    })) })),
  }
}

export function reportUrl(id: string) {
  return experimentRoot + '/' + encodeURIComponent(id) + '/report'
}

// A saved comparison owns its scores, configuration and causes. Original runs may have different k.
export async function loadSnapshot(base: string, trial: string, scenario: string, id?: string): Promise<Comparison> {
  const res = id ? await fetch(reportUrl(id)) : await fetch(experimentRoot, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ baseline_run_id: base, experiment_run_id: trial, scenario: scene(scenario) }),
  })
  if (!res.ok) throw Error('读取实验快照失败，HTTP ' + res.status)
  const data: Snapshot = await res.json()
  if (!data.experiment_id || (id && data.experiment_id !== id) || data.baseline.run_id !== base ||
    data.experiment.run_id !== trial || data.scenario !== scene(scenario)) throw Error('实验快照与当前选择不一致。')
  // A trace belongs to the frozen comparison, not to the latest attempt for a question.
  const trace = new Map<string, { baseline?: string; experiment?: string } | undefined>()
  for (const t of data.trace ?? []) {
    trace.set(t.case_id, trace.has(t.case_id) ? undefined :
      { baseline: t.baseline?.attempt_id, experiment: t.experiment?.attempt_id })
  }
  const factors = data.changed_factors.map(k => names[k] ?? k)
  if (data.other_changes?.includes('judge_status')) factors.push('裁判启用状态')
  const rows = metrics.map(({ key, label, wire }): ComparisonRow => {
    const m = data.metrics[wire]
    return { key, label, baseline: m.baseline, experiment: m.experiment, delta: m.delta, count: m.count,
      changes: m.cases.filter(c => c.delta !== 0).map(c => {
        const cause = c.delta < 0 ? c.attribution : c.baseline_attribution
        return { id: c.case_id, attempts: trace.get(c.case_id), key, label, before: c.baseline, after: c.experiment,
          cause: Object.hasOwn(causes, cause) ? cause : 'insufficient_evidence' }
      }),
      exclusions: m.exclusions.map(e => ({ id: e.case_id, reason: Object.entries(e.reasons)
        .map(([side, reason]) => (names[side] ?? side) + '：' + (names[reason] ?? reason)).join('、') })),
    }
  })
  const changes = rows.flatMap(row => row.changes)
  return { snapshotId: data.experiment_id, scenario, baseline: meta(data.baseline), experiment: meta(data.experiment),
    cut: data.common_k, rows, drops: changes.filter(c => c.after < c.before), gains: changes.filter(c => c.after > c.before),
    factor: factors.join('、') || '未检出已知配置差异',
    warnings: data.warnings, limits: data.limits, conclusion: data.conclusion }
}
