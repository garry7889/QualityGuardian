import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { qualityApi } from '@/api'
import { createHttpQualityApi } from '@/api/httpApi'
import SummaryView from '@/views/dashboard/SummaryView.vue'
import { createTestRouter } from '@/test/router'

async function open(path = '/?batch=R2-DEMO') {
  const router = createTestRouter()
  await router.push(path)
  const wrapper = mount(SummaryView, {
    global: { plugins: [router], stubs: { RetrievalBarChart: true, ComparisonCharts: true } },
  })
  await flushPromises()
  return { wrapper, router }
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('reuses the operation until receipt and refresh, then assigns a new ID on explicit retry', async () => {
  const retry = vi.spyOn(qualityApi, 'retry')
    .mockRejectedValueOnce(new TypeError('回执丢失'))
    .mockResolvedValueOnce({ D05: 2 })
    .mockResolvedValueOnce({ D05: 3 })
  const progress = vi.spyOn(qualityApi, 'progress')
    .mockRejectedValueOnce(new Error('查询断网'))
    .mockResolvedValue({ processed: 6, total: 6, failed: 1, checks: [] })
  const { wrapper } = await open()
  const click = async () => {
    await wrapper.get('.retry button').trigger('click')
    await flushPromises()
  }
  await click()
  expect(progress).not.toHaveBeenCalled()
  expect(wrapper.get('.retry button').text()).toContain('确认')
  await click()
  expect(retry.mock.calls[1]).toEqual(retry.mock.calls[0])
  expect(wrapper.get('.retry button').text()).toContain('恢复查询')
  await click()
  expect(retry).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.retry').text()).toContain('重跑完成')
  await click()
  expect(retry).toHaveBeenCalledTimes(3)
  expect(retry.mock.calls[2][1]).not.toBe(retry.mock.calls[0][1])
  wrapper.unmount()
})

it('shows a definite 409 rejection instead of asking to confirm an unknown outcome', async () => {
  vi.spyOn(qualityApi, 'retry').mockImplementation(createHttpQualityApi().retry)
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ detail: 'run_in_progress' }, { status: 409 })))
  const { wrapper } = await open()
  await wrapper.get('.retry button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.retry').text()).toContain('批次运行中')
  expect(wrapper.get('.retry button').text()).toContain('仅重跑最终失败题')
  wrapper.unmount()
})

it('resumes a failed progress GET without another retry POST and waits for fresh results', async () => {
  const http = createHttpQualityApi()
  vi.spyOn(qualityApi, 'retry').mockImplementation(http.retry)
  vi.spyOn(qualityApi, 'progress').mockImplementation(http.progress)
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ groups: { D05: 2 } }, { status: 202 }))
    .mockRejectedValueOnce(new Error('网络中断'))
    .mockResolvedValueOnce(Response.json({ processed: 6, total: 6, failed: 1, cases: [] }))
  vi.stubGlobal('fetch', fetch)
  const { wrapper } = await open()
  const batch = await qualityApi.getBatch('R2-DEMO')
  let finish!: () => void
  vi.spyOn(qualityApi, 'getBatch').mockImplementationOnce(() =>
    new Promise(resolve => { finish = () => resolve(batch) }))
  const button = () => wrapper.get('.retry button')
  await button().trigger('click')
  await flushPromises()
  expect(wrapper.get('.retry').text()).toContain('D05 · 第 2 组尝试')
  expect(button().text()).toContain('恢复查询')
  await button().trigger('click')
  await flushPromises()
  expect(fetch.mock.calls.map(([path, options]) => [options.method ?? 'GET', path])).toEqual([
    ['POST', '/runs/R2-DEMO/retry'], ['GET', '/runs/R2-DEMO'], ['GET', '/runs/R2-DEMO'],
  ])
  expect(button().attributes('disabled')).toBeDefined()
  finish()
  await flushPromises()
  expect(button().text()).toContain('仅重跑最终失败题')
  expect(button().attributes('disabled')).toBeUndefined()
  wrapper.unmount()
})

it('resumes polling after timeout and removes retry when the failures are resolved', async () => {
  const { wrapper } = await open()
  const batch = await qualityApi.getBatch('R2-DEMO')
  for (const item of batch.cases) item.finalFailed = false
  vi.spyOn(qualityApi, 'getBatch').mockResolvedValueOnce(batch)
  const retry = vi.spyOn(qualityApi, 'retry').mockResolvedValue({ D05: 2 })
  const progress = vi.spyOn(qualityApi, 'progress')
    .mockResolvedValue({ processed: 5, total: 6, failed: 0, checks: [] })
  vi.useFakeTimers({ toFake: ['setTimeout'] })
  await wrapper.get('.retry button').trigger('click')
  await vi.advanceTimersByTimeAsync(120_000)
  expect(wrapper.get('.retry button').text()).toContain('恢复查询')
  progress.mockResolvedValueOnce({ processed: 6, total: 6, failed: 0, checks: [] })
  await wrapper.get('.retry button').trigger('click')
  await flushPromises()
  expect(retry).toHaveBeenCalledTimes(1)
  expect(wrapper.find('.retry button').exists()).toBe(false)
  expect(wrapper.get('.retry').text()).toContain('重跑完成')
  wrapper.unmount()
})

it.each(['empty', 'error'])('reloads the latest batch after an initial %s list', async (state) => {
  const list = vi.spyOn(qualityApi, 'listBatches')
  if (state === 'empty') list.mockResolvedValueOnce([])
  else list.mockRejectedValueOnce(new Error('列表暂不可用'))
  const { wrapper, router } = await open('/?quality=failed')
  await wrapper.get('.error-card button').trigger('click')
  await flushPromises()
  expect(list).toHaveBeenCalledTimes(2)
  expect(router.currentRoute.value.query).toEqual({ batch: 'R2-DEMO', quality: 'failed' })
  expect(wrapper.get('.case-table').text()).toContain('D05')
  wrapper.unmount()
})

it('keeps a selected batch and its filters when retrying a failed list request', async () => {
  const list = vi.spyOn(qualityApi, 'listBatches').mockRejectedValueOnce(new Error('列表暂不可用'))
  const { wrapper, router } = await open('/?batch=R1-Q1-001&q=Q1')
  await wrapper.get('.error-card button').trigger('click')
  await flushPromises()
  expect(list).toHaveBeenCalledTimes(2)
  expect(router.currentRoute.value.query).toEqual({ batch: 'R1-Q1-001', q: 'Q1' })
  expect(wrapper.get('.case-table').text()).toContain('Q1')
  wrapper.unmount()
})
