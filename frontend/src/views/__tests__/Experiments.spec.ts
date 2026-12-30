import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Packer } from 'docx'
import { strFromU8, unzipSync } from 'fflate'
import { createTestRouter } from '@/test/router'
import { createHttpQualityApi } from '@/api/httpApi'
import { loadRounds, readRetest, retest } from '@/api/experiments'
import { exampleRounds, rawRounds } from '@/api/r3Sample'
import { changeSummary, metrics, compare, representative, trendPoint } from '@/domain/experiments'
import { loadSnapshot } from '@/api/snapshot'
import { downloadReport, publicId, reportDocument } from '@/api/report'
import App from '@/App.vue'

const [,gap,,small,base,trial] = exampleRounds
afterEach(() => vi.unstubAllGlobals())

it.each([
  [5, 1, true, 30, '候选数量 top-k、计分位置 k', true],
  [5, 3, true, 30, '候选数量 top-k', false],
  [3, 1, true, 30, '计分位置 k', false],
  [5, 5, true, 30, '候选数量 top-k', false],
  [3, 3, true, 30, '未检出已知配置差异', false],
  [3, 3, false, 30, '裁判启用状态', false],
  [3, 3, true, 60, '问答超时（秒）', false],
  [5, 1, false, 60, '候选数量 top-k、裁判启用状态、计分位置 k、问答超时（秒）', true],
] as const)('compares top-k %i, k %i, judge %s and timeout %i offline', (topK,k,judge,timeout,summary,multi) => {
  const a = { ...base, settings: { ...base.settings, timeout: 30 } }
  const b = { ...base, k, settings: { ...base.settings, topK, judge, timeout } }
  for (const report of [compare(a,b), compare(b,a)]) {
    expect(report.factor).toBe(summary)
    expect(report.cut).toBe(Math.min(3,k))
    expect(report.warnings.includes('多项变化，无法单独归因。')).toBe(multi)
  }
})

it('exports offline cuts, judge and timeout changes from the displayed comparison', async () => {
  const a = { ...base, settings: { ...base.settings, timeout: 30 } }
  const b = { ...trial, k: 1, settings: { ...trial.settings, judge: false, timeout: 60 } }
  const result = compare(a,b)
  const files = unzipSync(await Packer.toBuffer(reportDocument(result,true)))
  const xml = strFromU8(files['word/document.xml'])
  expect(result.factor).toBe('候选数量 top-k、裁判启用状态、计分位置 k、问答超时（秒）')
  for (const s of [result.factor, '多项变化，无法单独归因。', '问答超时（秒） 30 → 60', result.conclusion])
    expect(xml).toContain(s)
  expect(xml).not.toContain(a.cases[0].question)
})

it('keeps independent cuts on a cap conflict and never echoes an unknown configuration key', () => {
  const b = { ...trial, settings: { ...trial.settings, requested: 4, topKConflict: true } }
  expect(compare(base,b).factor).toBe('候选数量 top-k、计分位置 k')
  expect(changeSummary([], ['policy.concurrency', 'policy.retries', 'policy.idempotent', 'secret']))
    .toBe('并发数、重试次数、问答幂等开关、其他配置')
})

it('keeps missing trial means null, and valid zero in its own denominator', () => {
  expect(trendPoint(gap, 'all').metrics[2]).toMatchObject({ average: null, validCount: 0 })
  expect(trendPoint(trial, 'single_hop').metrics[0]).toMatchObject({ zeroCount: 1, validCount: 3 })
  expect(trendPoint(trial, 'refusal').metrics[0].average).toBeNull()
})
it('uses per-metric intersections and a common retrieval cutoff, not full-run means', () => {
  const result = compare(base, trial)
  expect(result.cut).toBe(3)
  expect(result.rows.map(r => r.count)).toEqual([6,6,2,7])
  expect(result.rows[1].experiment).toBeCloseTo(4/9)
  expect(result.rows[3].delta).toBeCloseTo(-1/7)
  expect(new Set(result.drops.map(c => c.cause))).toEqual(new Set([
    'retrieval_miss','context_lost','generation_omission','insufficient_evidence',
  ]))
  expect(representative(result.drops).map(c => c.id)).toEqual(['Q01','Q02','Q03'])
})
it('flags configuration drift, excludes unanchored cases, and rejects different questions', () => {
  const result = compare(small, trial)
  expect(result.warnings.join()).toMatch(/多项变化.*跨粒度/)
  expect(result.rows[0].exclusions).toContainEqual({ id: 'Q07', reason: '版本或原文锚点未对齐' })
  const changed = structuredClone(trial)
  changed.cases[0].question = '另一道题'
  expect(compare(base,changed).rows[0].count).toBe(5)
  expect(compare(base,trial,'refusal').rows[0].delta).toBeNull()
})
it('maps HTTP flags and reads real rounds in chronological order without using the samples as fallback', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ items: [rawRounds[5], rawRounds[4]] }))
    .mockResolvedValueOnce(Response.json(rawRounds[4]))
    .mockResolvedValueOnce(Response.json({ ...rawRounds[5], multi_factor_warning: true, cross_granularity: true }))
  vi.stubGlobal('fetch', fetch)
  const { rounds } = await loadRounds(createHttpQualityApi(), false)
  expect(rounds.map(b => b.batchId)).toEqual(['R3-05','R3-06'])
  expect(compare(rounds[0],rounds[1]).warnings.join()).toMatch(/多项变化.*跨粒度/)
})
it('creates a distinct retest for unique case IDs and leaves the source report unchanged', async () => {
  const data = compare(base,trial)
  const before = JSON.stringify(data)
  const items = data.drops.map(c => ({
    case_id: c.id, metric: metrics.find(m => m.key === c.key)!.wire, retest: 1,
    verdict: c.key === 'recallAtK' ? 'incomparable' : 'recovered',
    reason: c.key === 'recallAtK' ? 'configuration_conflict' : null,
    conflicts: c.key === 'recallAtK' ? ['top_k'] : [],
  })).reverse()
  const receipt = { run_id: 'new', experiment_id: 'e1' }
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json(receipt, { status: 202 }))
    .mockResolvedValueOnce(Response.json({ ...receipt, status: 'completed', items }))
  vi.stubGlobal('fetch', fetch)
  const result = await retest(false, base.batchId, trial.batchId, data.drops, 'all', 'e1')
  expect(fetch.mock.calls[0][0]).toBe('/experiments/retests')
  expect(JSON.parse(fetch.mock.calls[0][1].body).case_ids).toEqual(['Q01','Q02','Q03','Q05'])
  expect(JSON.parse(fetch.mock.calls[0][1].body).experiment_id).toBe('e1')
  expect(fetch.mock.calls[1][0]).toBe('/experiments/retests/new')
  expect(result.changes[0]).toMatchObject({ score: 1, verdict: '不可比', detail: '配置冲突 · top_k' })
  expect(result.changes[1].verdict).toBe('已恢复')
  expect(JSON.stringify(data)).toBe(before)
  const row = readRetest({ run_id: 'new', cases: [{ case_id: 'Q01', scores: {
    recall: { status: 'valid', value: 1 }, precision: { status: 'valid', value: 0 },
  } }] }, data.drops)
  expect(row.changes.slice(0,3).map(c => c.verdict)).toEqual(['已恢复','仍退步','不可比'])
})
it('explains a missing R3 interface and never retries through the ordinary failure endpoint', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response('', { status: 404 }))
  vi.stubGlobal('fetch', fetch)
  await expect(retest(false,base.batchId,trial.batchId,compare(base,trial).drops,'all','e2')).rejects.toThrow('尚未开放')
  expect(fetch).toHaveBeenCalledTimes(1)
})
it('filters regressions, opens case evidence, returns to the retest and previews the same report', async () => {
  const router = createTestRouter()
  await router.push('/experiments?metric=relevancy')
  const wrapper = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  expect(wrapper.findAll('.drops tbody tr')).toHaveLength(4)
  await wrapper.get('.section-head .btn').trigger('click')
  await flushPromises()
  expect(wrapper.get('.retest').text()).toMatch(/已恢复.*仍退步.*不可比/)
  await wrapper.get('.drops a').trigger('click')
  await flushPromises()
  expect(wrapper.get('.cause').text()).toContain('漏检')
  await wrapper.get('.back-link').trigger('click')
  await flushPromises()
  expect(wrapper.find('.retest').exists()).toBe(true)
  await wrapper.get('.lab-head a').trigger('click')
  await flushPromises()
  expect(wrapper.get('.conclusions').text()).toContain('优先复测')
  expect(wrapper.get('.comparison-table').text()).toContain('-0.143')
  wrapper.unmount()
})
it('limits export identifiers to safe values', () => {
  expect(publicId('R3-06')).toBe('R3-06')
  expect(publicId('Bearer token')).toBe('已隐藏')
  expect(publicId('https://example.invalid/?secret=private')).toBe('已隐藏')
})
it('reuses a lost retest receipt and never posts again after a polling failure', async () => {
  const change = compare(base, trial).drops[0]
  const receipt = { run_id: 'R', experiment_id: 'E' }
  const fetch = vi.fn().mockRejectedValueOnce(Error('lost'))
    .mockResolvedValueOnce(Response.json(receipt, {status: 202}))
    .mockResolvedValueOnce(new Response(null, {status: 503}))
    .mockResolvedValueOnce(Response.json({ ...receipt, status:'completed', items:[
      { case_id: change.id, metric:'recall', retest:0, verdict:'still_regressed', reason:null, conflicts:[] },
    ] }))
  vi.stubGlobal('fetch', fetch)
  const perform = () => retest(false,base.batchId,trial.batchId,[change],change.key,'E')
  await expect(perform()).rejects.toThrow('lost')
  await expect(perform()).rejects.toThrow('继续查询')
  expect((await perform()).changes[0]).toMatchObject({score:0,verdict:'仍退步'})
  expect(fetch.mock.calls[0][1].body).toBe(fetch.mock.calls[1][1].body)
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/experiments/retests','/experiments/retests',
    '/experiments/retests/R','/experiments/retests/R'])
})

it('keeps the saved policy warning, limit, conclusion and side-specific causes', async () => {
  const row = { baseline:1, experiment:0.5, delta:-0.5, count:1, exclusions:[],
    cases:[{case_id:'Q1', baseline:1, experiment:0.5, delta:-0.5, attribution:'retrieval_miss'}] }
  const empty = { baseline:null, experiment:null, delta:null, count:0, cases:[],
    exclusions:[{case_id:'Q1', reasons:{experiment:'context_missing'}}] }
  const report = { experiment_id:'E', scenario:'direct', common_k:2, changed_factors:['rerank'], other_changes:['judge_status'],
    baseline:{run_id:'A',config:{k:2}}, experiment:{run_id:'B',config:{k:3}},
    warnings:['多项变化，无法单独归因。','问答超时（秒） 30 → 60'], limits:['限制原文'], conclusion:'结论原文',
    metrics:{recall:row, precision:{...row,cases:[{case_id:'Q1', baseline:0, experiment:0.5, delta:0.5,
      baseline_attribution:'generation_omission', attribution:'context_lost'}],baseline:0,delta:0.5},
      faithfulness:empty, relevancy:empty} }
  const fetch = vi.fn().mockResolvedValueOnce(Response.json(report))
    .mockResolvedValueOnce(Response.json(report)).mockResolvedValueOnce(new Response('<html>error</html>'))
  vi.stubGlobal('fetch',fetch)
  const c = await loadSnapshot('A','B','single_hop')
  expect(JSON.parse(fetch.mock.calls[0][1].body).scenario).toBe('direct')
  expect(c).toMatchObject({warnings:report.warnings, limits:report.limits, conclusion:report.conclusion,cut:2})
  expect(c.factor).toBe('重排序、裁判启用状态')
  expect(c.drops[0].cause).toBe('retrieval_miss')
  expect(c.gains[0].cause).toBe('generation_omission')
  expect(c.rows[2].exclusions[0].reason).toContain('缺少生成上下文')
  await expect(loadSnapshot('B','A','single_hop','E')).rejects.toThrow('不一致')
  await expect(downloadReport(c,false)).rejects.toThrow('无法获取 Word 报告')
  expect(fetch.mock.calls[2][0]).toBe('/experiments/E/report.docx')
})

it('distinguishes a judge switch from a rerank-only change without filling missing scores', async () => {
  const reranked = exampleRounds[2]
  const both = compare(gap, reranked)
  expect(both.factor).toBe('重排序、裁判启用状态')
  expect(both.warnings.join()).toContain('多项变化，无法单独归因')
  expect(both.rows.map(r => r.count)).toEqual([6,6,0,0])
  expect(both.rows.slice(2).every(r => r.baseline === null && r.experiment === null && r.delta === null)).toBe(true)
  const single = compare(base,reranked)
  expect(single.factor).toBe('重排序')
  expect(single.warnings).toEqual([])
  const router = createTestRouter()
  await router.push('/report?base=R3-02&experiment=R3-03')
  const page = mount(App, { global:{ plugins:[router] } })
  await flushPromises()
  expect(page.get('.configs').text()).toMatch(/裁判关闭.*裁判开启/)
  expect(page.get('.conclusions').text()).toContain('无法单独归因')
  page.unmount()
})
