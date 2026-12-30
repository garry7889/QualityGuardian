import type { BatchMeta, EvaluationBatch, EvaluationCase, MetricKey } from './types'
import { metricValueFor, scenarioGroup, summarizeCases } from './summarize'
import { metricStatusLabel } from './metrics'
import { formatChartScore } from '@/charts/chartTheme'

export const metrics = [
  { key: 'recallAtK', label: 'Recall@k', wire: 'recall' },
  { key: 'precisionAtK', label: 'Precision@k', wire: 'precision' },
  { key: 'faithfulness', label: 'Faithfulness', wire: 'faithfulness' },
  { key: 'relevancy', label: 'Relevancy', wire: 'relevancy' },
] as const
export const causes = {
  retrieval_miss: '漏检', context_lost: '上下文丢失',
  generation_omission: '生成遗漏', insufficient_evidence: '证据不足，暂不归因',
}
export type Cause = keyof typeof causes
export interface Settings {
  requested?: number
  timeout?: number
  concurrency?: number
  retries?: number
  idempotent?: boolean
  topKConflict?: boolean
  topK?: number
  chunkSize?: number
  rerank?: boolean
  judge?: boolean
  stage?: string
  multiFactor?: boolean
  observation?: boolean
}
export interface Change {
  id: string
  key: MetricKey
  label: string
  before: number
  after: number
  attempts?: { baseline?: string; experiment?: string }
  cause: Cause
}
export function representative(changes: Change[]) {
  const seen = new Set<string>()
  return changes.filter(c => {
    if (seen.has(c.id)) return false
    seen.add(c.id)
    return true
  }).slice(0, 3)
}
export interface ComparisonRow {
  label: string
  key: MetricKey
  baseline: number | null
  experiment: number | null
  delta: number | null
  count: number
  exclusions: { id: string; reason: string }[]
  changes: Change[]
}
export function signed(n: number | null) {
  return (n != null && n > 0 ? '+' : '') + formatChartScore(n)
}

// Offline comparisons and reports saved before change_summary use the same allowlist.
const changeNames: Record<string, string> = {
  top_k: '候选数量 top-k', chunk_size: '分块大小', rerank: '重排序', k: '计分位置 k',
  adapter: '问答适配器', ranking_stage: '排名阶段', judge_status: '裁判启用状态',
  judge_model_ref: '裁判模型', prompt_ref: '裁判提示词', judge_endpoint_ref: '裁判服务地址',
  dependency_ref: '裁判依赖版本', judge_limits: '裁判运行参数', endpoint_ref: '问答服务地址',
  embedding_ref: '嵌入模型', service_version_ref: '问答服务版本',
  'policy.timeout': '问答超时（秒）', 'policy.concurrency': '并发数',
  'policy.retries': '重试次数', 'policy.idempotent': '问答幂等开关',
}
export function changeSummary(changed: string[], other: string[] = []) {
  return [...new Set([...changed, ...other])]
    .map(k => Object.hasOwn(changeNames, k) ? changeNames[k] : '其他配置')
    .join('、') || '未检出已知配置差异'
}

export function settingsLine(batch: BatchMeta) {
  const cfg = batch.settings
  const rerank = cfg?.rerank == null ? '未知' : cfg.rerank ? '开' : '关'
  const judge = cfg?.judge == null ? '未知' : cfg.judge ? '开启' : '关闭'
  const request = cfg?.requested == null ? '' : `请求 top-k ${cfg.requested}，生效 `
  const timeout = cfg?.timeout == null ? '' : `，超时 ${cfg.timeout} 秒`
  return `${request}top-k ${cfg?.topK ?? '未知'}，计分 k ${batch.k}，分块 ${cfg?.chunkSize ?? '未知'}，重排${rerank}，裁判${judge}${timeout}`
}

export function subset(batch: EvaluationBatch, scenario: string) {
  return batch.cases.filter(c => scenario === 'all' || scenarioGroup(c.scenario) === scenario)
}
export function trendPoint(batch: EvaluationBatch, scenario: string) {
  const cases = subset(batch, scenario)
  return {
    id: batch.batchId, failed: cases.filter(c => c.state === 'error').length,
    metrics: summarizeCases(cases, batch.k).metrics,
  }
}

export function causeFor(batch: EvaluationBatch, item: EvaluationCase, cut = batch.k): Cause {
  const ranks = item.response.rankedChunkIds
  const context = item.response.generationContext
  const refs = item.referenceChunkIds
  if (batch.indexVersion !== item.indexVersion || !ranks || !context?.some(s => s.trim()) ||
      item.state === 'error' || !item.includeInSingleTurnSummary || !refs.length) return 'insufficient_evidence'
  if (item.attribution && cut === batch.k) return item.attribution
  if (refs.some(id => !ranks.slice(0, cut).includes(id))) return 'retrieval_miss'
  const chunks = refs.map(id => batch.chunks.find(c => c.id === id && c.indexVersion === item.indexVersion))
  if (chunks.some(c => !c?.text.trim())) return 'insufficient_evidence'
  const normalize = (s: string) => s.replace(/\s+/g, '')
  if (chunks.some(c => !context.some(s => normalize(s).includes(normalize(c!.text))))) return 'context_lost'
  const rel = item.generation.relevancy
  if (rel.status === 'valid' && rel.value != null && rel.value < 1 && !item.actualRefusal) return 'generation_omission'
  return 'insufficient_evidence'
}

export function score(item: EvaluationCase | undefined, key: MetricKey): number | null {
  if (!item?.includeInSingleTurnSummary) return null
  const m = metricValueFor(item, key)
  return m.status === 'valid' && m.value != null && Number.isFinite(m.value) ? m.value : null
}

function exclusion(item: EvaluationCase | undefined, key: MetricKey, side: string) {
  if (!item) return side + '缺题'
  if (!item.includeInSingleTurnSummary) return side + '多轮单列'
  if (item.state === 'error') return side + '执行失败'
  if (score(item, key) === null) return side + metricStatusLabel(metricValueFor(item, key))
  return ''
}
function atCut(item: EvaluationCase, k: number, key: MetricKey) {
  const ids = new Set(item.response.rankedChunkIds!.slice(0, k))
  const refs = new Set(item.referenceChunkIds)
  const hits = [...refs].filter(id => ids.has(id)).length
  return hits / (key === 'recallAtK' ? refs.size : k)
}

export function compare(baseline: EvaluationBatch, experiment: EvaluationBatch, scenario = 'all') {
  const left = new Map(subset(baseline, scenario).map(c => [c.caseId, c]))
  const right = new Map(subset(experiment, scenario).map(c => [c.caseId, c]))
  const ids = new Set([...left.keys(), ...right.keys()])
  const a = baseline.settings, b = experiment.settings
  const factors = ['topK', 'chunkSize', 'rerank'] as const
  const changed = factors.filter(k => a?.[k] != null && b?.[k] != null && a[k] !== b[k])
  const wire = { topK: 'top_k', chunkSize: 'chunk_size', rerank: 'rerank' }
  const other: string[] = []
  if (a?.stage !== b?.stage) other.push('ranking_stage')
  if (a?.judge !== b?.judge) other.push('judge_status')
  const linked = [baseline, experiment].every(({ k, settings: s }) =>
    s?.topK === k && (s.requested ?? k) === k && !s.topKConflict)
  if (baseline.k !== experiment.k && !linked) other.push('k')
  const policy: string[] = []
  const show = (v?: number | boolean) => v == null ? '未知' : typeof v === 'boolean' ? (v ? '开' : '关') : String(v)
  for (const key of ['timeout', 'concurrency', 'retries', 'idempotent'] as const) {
    if (a?.[key] === b?.[key]) continue
    const name = 'policy.' + key
    other.push(name)
    policy.push(changeNames[name] + ' ' + show(a?.[key]) + ' → ' + show(b?.[key]))
  }
  const grain = changed.includes('chunkSize') || !!b?.observation || !!a?.observation
  const remap = grain || baseline.indexVersion !== experiment.indexVersion
  const warnings: string[] = []
  if (changed.length + other.length > 1 || a?.multiFactor || b?.multiFactor) warnings.push('多项变化，无法单独归因。')
  if (policy.length) warnings.push('运行策略变化包括' + policy.join('、') + '，可能影响有效题范围。')
  if (grain) warnings.push('跨粒度检索值仅供观察，不可单凭检索升分判定改善。')
  if (factors.some(k => a?.[k] == null || b?.[k] == null) || a?.topKConflict || b?.topKConflict ||
      a?.judge == null || b?.judge == null) warnings.push('实际配置不完整或与请求冲突，无法核实单因素变化。')
  if (baseline.datasetVersion !== experiment.datasetVersion || remap) {
    warnings.push('题集或索引版本不同。仅比较问题一致且原文位置已对齐的题目。')
  }
  if (other.length) warnings.push('存在额外配置变化，相关结果仅供观察。')
  const cut = Math.min(baseline.k, experiment.k)
  const rows = metrics.map(({ key, label }): ComparisonRow => {
    const changes: Change[] = [], exclusions: ComparisonRow['exclusions'] = []
    const retrieval = key === 'recallAtK' || key === 'precisionAtK'
    let sumA = 0, sumB = 0, count = 0
    for (const id of ids) {
      const x = left.get(id), y = right.get(id)
      const reason = [exclusion(x, key, '基线'), exclusion(y, key, '实验')].filter(Boolean).join('、')
      if (!x || !y || reason) { exclusions.push({ id, reason }); continue }
      if (x.question !== y.question || x.groundTruth !== y.groundTruth || x.scenario !== y.scenario ||
          x.historyKey !== y.historyKey) {
        exclusions.push({ id, reason: '题目、历史或标注不一致' }); continue
      }
      if (x.indexVersion !== baseline.indexVersion || y.indexVersion !== experiment.indexVersion ||
          ((remap || baseline.datasetVersion !== experiment.datasetVersion) && (!x.anchor || x.anchor !== y.anchor))) {
        exclusions.push({ id, reason: '版本或原文锚点未对齐' }); continue
      }
      const recut = retrieval && baseline.k !== experiment.k
      if (recut && [x,y].some(c => !c.response.rankedChunkIds || !c.referenceChunkIds.length)) {
        exclusions.push({ id, reason: '无法按共同 k 复算' }); continue
      }
      const before = recut ? atCut(x, cut, key) : score(x, key)!
      const after = recut ? atCut(y, cut, key) : score(y, key)!
      sumA += before
      sumB += after
      count++
      if (before !== after) {
        const side = after < before ? experiment : baseline
        const cause = causeFor(side, after < before ? y : x, retrieval ? cut : side.k)
        changes.push({ id, key, label, before, after, cause })
      }
    }
    return { label, key, baseline: count ? sumA/count : null, experiment: count ? sumB/count : null,
      delta: count ? (sumB-sumA)/count : null, count, exclusions, changes }
  })
  const changes = rows.flatMap(r => r.changes)
  const drops = changes.filter(c => c.after < c.before)
  const gains = changes.filter(c => c.after > c.before)
  const factor = changeSummary(changed.map(k => wire[k]), other)
  const limits = [...warnings]
  if (rows.some(r => r.count < 5)) limits.push('部分指标共同有效题不足 5 道，样本有限，建议扩样复验。')
  if (baseline.k !== experiment.k) limits.push('检索分和检索归因均按两轮共同截断位置 k = ' + cut + ' 复算。')
  const conclusion = !rows.some(r => r.count) ? '没有共同有效题，无法给出配置建议。'
    : `共 ${gains.length} 项题目指标改善，${drops.length} 项退步。` +
      (warnings.length || !changed.length ? '保留观察结果，先核实控制变量与证据。'
        : drops.length ? '建议保留基线，优先复测退步题，再决定是否采用实验配置。'
        : '建议在相同场景扩样验证实验配置，并核对耗时和截断损失。')
  return { baseline, experiment, scenario, rows, drops, gains, factor, limits, warnings, conclusion, cut }
}
export type Comparison = Omit<ReturnType<typeof compare>, 'baseline' | 'experiment'> & {
  baseline: BatchMeta
  experiment: BatchMeta
  snapshotId?: string
}
export interface TrendPoint {
  id: string
  failed: number
  metrics: { key: MetricKey; label: string; average: number | null; validCount: number }[]
}
