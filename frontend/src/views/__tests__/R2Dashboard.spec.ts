import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import App from '@/App.vue'
import JudgePanel from '@/components/JudgePanel.vue'
import { createTestRouter } from '@/test/router'
import { formatChartScore } from '@/charts/chartTheme'
import { createHttpQualityApi } from '@/api/httpApi'
import { adaptJudgment, adaptHistory } from '@/api/judgment'

vi.mock('@/charts/RetrievalBarChart.vue', () => ({ default: { template: '<div />' } }))

async function open(path = '/?batch=R2-DEMO') {
  const router = createTestRouter()
  await router.push(path)
  const wrapper = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return { router, wrapper }
}
afterEach(() => vi.unstubAllGlobals())

it('locates quotes only in the specified context and ignores whitespace differences alone', async () => {
  const fact = { statement: '周期', supported: true, contextIndex: 1, quote: '  每\t90\n天  ' }
  const facts = [
    fact, { ...fact, quote: ' \n ' }, { ...fact, quote: '每 99 天' },
    { ...fact, contextIndex: 0 }, { ...fact, contextIndex: 2 },
  ]
  const panel = mount(JudgePanel, {
    props: { data: { refs: {}, facts }, contexts: ['每 30 天', '甲类每  90 天维护一次。'] },
  })
  expect(panel.findAll('.fact').map(line => line.find('.locate').exists()))
    .toEqual([true, false, false, false, false])
  await panel.get('.locate').trigger('click')
  expect(panel.emitted('locate')).toEqual([[1]])
  panel.unmount()
})

it('filters radar, groups and table together, retaining the selection on return', async () => {
  const { wrapper, router } = await open()
  const groups = wrapper.findAll('.group-links button')
  await groups[1].trigger('click')
  await flushPromises()
  expect(wrapper.findAll('.case-table tbody tr')).toHaveLength(2)
  expect(wrapper.get('.radar').attributes('aria-label')).toContain('Recall@3 0.250 有效 2 题')
  expect(groups[0].attributes('disabled')).toBeDefined()
  await wrapper.get('[aria-label="质量筛选"]').setValue('low')
  await flushPromises()
  await wrapper.get('.open-button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.fact.unsupported, .fact .unsupported').text()).toBe('无依据')
  expect(wrapper.get('.ragas').text()).toContain('1.000')
  await wrapper.get('.back-link').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ batch: 'R2-DEMO', scenario: 'multi_hop', quality: 'low' })
  wrapper.unmount()
})

it('never interprets missing data or execution failure as a low score', async () => {
  const { wrapper } = await open('/?batch=R2-DEMO&quality=low')
  expect(wrapper.get('.case-table').text()).toContain('D06')
  expect(wrapper.get('.case-table').text()).not.toContain('D05')
  expect(wrapper.get('.case-table').text()).not.toContain('D03')
  expect(formatChartScore(null)).toBe('—')
  expect(formatChartScore(0)).toBe('0.000')
  await wrapper.get('[aria-label="质量筛选"]').setValue('failed')
  await flushPromises()
  expect(wrapper.findAll('.case-table tbody tr')).toHaveLength(1)
  expect(wrapper.get('.case-table').text()).toContain('D05')
  wrapper.unmount()
})

it('appends reviews separately for each score and preserves the original judgment', async () => {
  const { wrapper } = await open('/batches/R2-DEMO/cases/D01')
  const original = wrapper.get('.generation-grid').text()
  for (const note of ['核对引文', '补充说明']) {
    await wrapper.get('textarea').setValue(note)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
  }
  expect(wrapper.findAll('.record')).toHaveLength(2)
  expect(wrapper.get('.generation-grid').text()).toBe(original)
  await wrapper.get('[aria-label="复核指标"]').setValue('relevancy')
  await flushPromises()
  expect(wrapper.findAll('.record')).toHaveLength(0)
  wrapper.unmount()
})

it('refreshes final failures without duplicating a case and preserves the previous attempts', async () => {
  const { wrapper } = await open()
  await wrapper.get('.retry button').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.retry').text()).toContain('重跑完成'))
  expect(wrapper.find('.retry button').exists()).toBe(false)
  const rows = wrapper.findAll('.case-table tbody tr')
  expect(rows).toHaveLength(6)
  await rows[4].trigger('click')
  await flushPromises()
  expect(wrapper.findAll('.attempts > div')).toHaveLength(4)
  wrapper.unmount()
})

it('shows the affected case on a blocked batch and handles stale revisions and retry conflicts', async () => {
  const conflict = (detail: string) => new Response(JSON.stringify({ detail }), { status: 409 })
  const fetch = vi.fn()
    .mockResolvedValueOnce(conflict('run_in_progress'))
    .mockResolvedValueOnce(Response.json({ cases: [{ case_id: 'A', status: 'pending_check' }] }))
    .mockResolvedValueOnce(conflict('stale_revision'))
    .mockResolvedValueOnce(conflict('only_final_failures'))
  vi.stubGlobal('fetch', fetch)
  const api = createHttpQualityApi()
  await expect(api.getBatch('R')).rejects.toThrow('存在待核验请求（A）')
  await expect(api.review({ scoreId: 8, revision: 2, conclusion: '同意', note: '核对' })).rejects.toThrow('刷新')
  expect(JSON.parse(fetch.mock.calls[2][1].body)).toEqual({
    score_id: 8, revision: 2, conclusion: '同意', note: '核对',
  })
  await expect(api.retry('R', 'retry-1')).rejects.toThrow('最终失败题')
  expect(JSON.parse(fetch.mock.calls[3][1].body)).toEqual({ operation_id: 'retry-1' })
})

it('keeps unavailable tool results separate and retains receipt resolution', () => {
  const row = adaptJudgment({
    ragas: { custom: 0, value: null, status: 'failed', delta: null, exclusion: 'ragas_failed' },
  })
  expect(row.ragas).toMatchObject({ custom: 0, value: null, delta: null, exclusion: 'ragas_failed' })
  const attempts = adaptHistory({ status: 'succeeded', attempts: [{
    started_at: '2026-01-01T00:00:00Z', finished_at: '2026-01-01T00:00:01Z',
    request_id: 'r', group_no: 1, sequence: 1, error: 'timeout',
    resolution: { decision: 'processed', response: { status: 'refused' } },
  }] })
  expect(attempts[0]).toMatchObject({ duration: 1000, resolution: 'processed', status: 'refused', error: 'timeout' })
})
