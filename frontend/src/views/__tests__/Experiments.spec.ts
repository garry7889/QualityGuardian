import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createTestRouter } from '@/test/router'
import { createHttpQualityApi } from '@/api/httpApi'
import { loadRounds, readRetest, retest } from '@/api/experiments'
import { exampleRounds, rawRounds } from '@/api/r3Sample'
import { compare, representative, trendPoint } from '@/domain/experiments'
import { publicId } from '@/api/report'
import App from '@/App.vue'

const [,gap,,small,base,trial] = exampleRounds
afterEach(() => vi.unstubAllGlobals())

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
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ run_id: 'new' }, { status: 202 }))
    .mockResolvedValueOnce(Response.json({ run_id: 'new', status: 'completed', cases: [] }))
  vi.stubGlobal('fetch', fetch)
  const result = await retest(false, base.batchId, trial.batchId, data.drops, 'all')
  expect(fetch.mock.calls[0][0]).toBe('/experiments/retests')
  expect(JSON.parse(fetch.mock.calls[0][1].body).case_ids).toEqual(['Q01','Q02','Q03','Q05'])
  expect(result.changes.every(c => c.verdict === '不可比')).toBe(true)
  expect(JSON.stringify(data)).toBe(before)
  const row = readRetest({ run_id: 'new', cases: [{ case_id: 'Q01', scores: {
    recall: { status: 'valid', value: 1 }, precision: { status: 'valid', value: 0 },
  } }] }, data.drops)
  expect(row.changes.slice(0,3).map(c => c.verdict)).toEqual(['已恢复','仍退步','不可比'])
})
it('explains a missing R3 interface and never retries through the ordinary failure endpoint', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response('', { status: 404 }))
  vi.stubGlobal('fetch', fetch)
  await expect(retest(false,base.batchId,trial.batchId,compare(base,trial).drops,'all')).rejects.toThrow('尚未开放')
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
