// 仅用专用本机测试库。执行方式见 docs/development/test-cases.md。
import { readFileSync } from 'node:fs'
import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createTestRouter } from '@/test/router'
import { summarizeCases } from '@/domain/summarize'
import { qualityApi, dataSourceMode } from '@/api'
import Summary from '@/views/dashboard/SummaryView.vue'
import Detail from '@/views/detail/DetailView.vue'
import RetryRun from '@/components/RetryRun.vue'

vi.mock('@/charts/RetrievalBarChart.vue', () => ({ default: { template: '<div />' } }))

const url = 'http://127.0.0.1:18011'
const live = it.skipIf(process.env.QA_R1_HTTP !== '1')
const read = name => JSON.parse(readFileSync('../examples/' + name + '.json', 'utf8'))
const q1 = read('evaluation/case')
const reply = read('qa/response')
const q2 = {
  ...q1, case_id: 'Q2', scenario: 'single_hop', reference_chunk_ids: ['C'],
  question: '乙类设备的维护周期是多少天？', ground_truth: '每 30 天维护一次。',
}
const second = {
  ...reply, case_id: 'Q2', request_id: 'qa-2', ranked_chunk_ids: ['C', 'B', 'A'],
  citations: ['C'], generation_context: ['乙类设备每 30 天维护一次。'], answer: '每 30 天维护一次。',
}
const q3 = {
  ...q1, case_id: 'Q3', scenario: 'refusal', reference_chunk_ids: [],
  question: '额定功率？', ground_truth: '资料不足',
}
const noEvidence = {
  ...reply, case_id: 'Q3', request_id: 'qa-3', citations: [], ranked_chunk_ids: [],
}

async function request(path, payload) {
  const res = await fetch(url + path, payload && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  })
  if (!res.ok) throw Error(path + ' HTTP ' + res.status)
  return res.json()
}

async function run(cases, responses) {
  expect(dataSourceMode).toBe('http')
  expect(import.meta.env.VITE_API_BASE_URL).toBe(url)
  const draft = await request('/datasets/import', cases)
  expect(draft.errors).toHaveLength(0)
  const version = await request('/datasets/' + draft.draft_id + '/publish', { confirm_multi_hop: true })
  const { run_id: id } = await request('/runs', {
    dataset_version_id: version.dataset_version_id, responses, k: 3, ranking_stage: 'post_rerank',
  })
  const path = '/runs/' + id
  let backend
  await vi.waitFor(async () => {
    backend = await request(path)
    expect(backend.status).toBe('completed')
  }, { timeout: 4000 })
  expect(await request(path + '?recompute=true')).toEqual(backend)
  const batches = await qualityApi.listBatches()
  expect(batches.some(b => b.batchId === id)).toBe(true)
  const batch = await qualityApi.getBatch(id)
  const raw = await request('/api/v1/evaluation/batches/' + id)
  expect(raw.metrics).toEqual(backend.metrics)
  const ui = summarizeCases(batch.cases, 3)
  return { backend, ui, id, batch, raw }
}

live('H01 Q1 列表、汇总、明细与原文', async () => {
  const { id, ui } = await run([q1], [reply])
  expect(ui.retrieval.recallAtK.average).toBe(0.5)
  expect(ui.retrieval.precisionAtK.average).toBe(1 / 3)
  const router = createTestRouter()
  await router.push('/?batch=' + id)
  await router.isReady()
  const mountView = component => mount(component, { global: { plugins: [router] } })
  const summary = mountView(Summary)
  try {
    await vi.waitFor(() => expect(summary.text()).toContain('0.500'))
    expect(summary.text()).toContain('0.333')
    expect(summary.get('.batch-title-row .status-badge').text()).toBe('HTTP API')
    expect(summary.text()).not.toContain('离线样例')
  } finally {
    summary.unmount()
  }
  await router.push('/batches/' + id + '/cases/Q1')
  const detail = mountView(Detail)
  try {
    await vi.waitFor(() => expect(detail.text()).toContain('命中块 B'))
    expect(detail.text()).toContain('遗漏块 A')
    expect(detail.find('.source-mark').text()).toBe('QG-1 属于甲类设备。')
  } finally {
    detail.unmount()
  }
}, 15000)

live('H02 应拒却作答，空排名也不进入均值', async () => {
  const { backend, ui } = await run([q1, q3], [reply, noEvidence])
  expect(backend.metrics.recall.mean).toBe(0.5)
  expect(backend.metrics.recall.valid).toBe(1)
  expect.soft(ui.retrieval.validCaseCount).toBe(backend.metrics.recall.valid)
  expect.soft(ui.retrieval.recallAtK.average).toBe(backend.metrics.recall.mean)
  expect.soft(ui.retrieval.precisionAtK.average).toBe(backend.metrics.precision.mean)
})

live('H03 缺生成上下文，实际拒答照常计数', async () => {
  const refusal = { ...noEvidence, status: 'refused', generation_context: null, answer: '资料不足' }
  const { backend, ui, raw } = await run([q1, q3], [reply, refusal])
  expect(backend.refused).toBe(1)
  const scores = raw.cases.find(c => c.case.case_id === 'Q3').scores
  expect(scores.faithfulness.reason).toBe('context_missing')
  expect(scores.relevancy.reason).toBe('judge_disabled')
  expect(ui.actualRefusalCases).toBe(backend.refused)
  expect(ui.generation.faithfulness.valueLabel).toBe('未评分')
  expect(ui.generation.faithfulness.pendingContextCount).toBe(1)
})

for (const [name, responses, reason] of [
  ['H04', [reply, { ...second, ranking_stage: 'pre_rerank' }], 'ranking_stage_mismatch'],
  ['H05', [reply], 'missing_fixture'],
  ['H10', [reply, { ...second, index_version: 'mock-v2' }], 'index_version_mismatch'],
]) {
  live(name + ' ' + reason + ' 应显示失败', async () => {
    const { backend, batch, raw } = await run([q1, q2], responses)
    expect(backend.metrics.recall.failed).toBe(1)
    expect(raw.cases.find(c => c.case.case_id === 'Q2').error).toBe(reason)
    const row = batch.cases.find(c => c.caseId === 'Q2')
    expect.soft(row.retrieval.recallAtK.status).toBe('scoring_failed')
    expect.soft(row.retrieval.precisionAtK.status).toBe('scoring_failed')
    expect.soft(row.state).toBe('error')
  })
}

for (const [name, ranking, status, mean] of [
  ['H06 null', null, 'missing', null],
  ['H07 空数组', [], 'valid', 0],
]) {
  live(name, async () => {
    const { backend, batch, ui } = await run([q1], [{ ...reply, ranked_chunk_ids: ranking }])
    expect(batch.cases[0].retrieval.recallAtK.status).toBe(status)
    expect(ui.retrieval.recallAtK.average).toBe(backend.metrics.recall.mean)
    expect(backend.metrics.recall.mean).toBe(mean)
  })
}

live('H08 S01 正常拒答与 Q1 混合', async () => {
  const refusal = { ...noEvidence, status: 'refused', answer: '资料不足' }
  const { ui, backend } = await run([q1, q3], [reply, refusal])
  expect(backend.refused).toBe(1)
  expect(ui.actualRefusalCases).toBe(1)
  expect(ui.retrieval.validCaseCount).toBe(1)
  expect(ui.retrieval.recallAtK.average).toBe(0.5)
  expect(ui.retrieval.precisionAtK.average).toBe(1 / 3)
})

live('H09 E01 两道题的请求与证据独立保存', async () => {
  const copy = structuredClone(second)
  const { id, backend, ui } = await run([q1, q2], [reply, copy])
  copy.ranked_chunk_ids.length = 0
  expect(backend.succeeded).toBe(2)
  expect(ui.retrieval.recallAtK.average).toBe(0.75)
  for (const fixture of [reply, second]) {
    const detail = await request('/runs/' + id + '/cases/' + fixture.case_id)
    expect(detail.attempt_id).toBeTruthy()
    expect(detail.request_id).toBe(fixture.request_id)
    expect(detail.response).toMatchObject(fixture)
  }
})

for (const lost of ['请求未送达', '202 回执丢失']) {
  live('R2 重跑恢复 · ' + lost + ' 后只创建第 2 组', async () => {
    const { id, batch } = await run([q1], [{ ...reply, index_version: 'mock-v2' }])
    expect(batch.cases[0].finalFailed).toBe(true)
    const path = '/runs/' + id
    const groups = async () => (await request(path + '/cases/Q1')).attempts.map(a => a.group_no)
    const original = globalThis.fetch
    const bodies = []
    const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      if (input !== url + path + '/retry') return original(input, init)
      bodies.push(JSON.parse(init.body))
      if (bodies.length === 1 && lost === '请求未送达') throw new TypeError(lost)
      const response = await original(input, init)
      expect(response.status).toBe(202)
      if (bodies.length === 1) throw new TypeError(lost)
      return response
    })
    const refresh = vi.fn(() => qualityApi.getBatch(id))
    const wrapper = mount(RetryRun, { props: { id, failures: 1, refresh } })
    try {
      await wrapper.get('button').trigger('click')
      await vi.waitFor(() => expect(wrapper.get('button').attributes('disabled')).toBeUndefined())
      await vi.waitFor(async () => {
        expect((await request(path)).status).toBe('completed')
        expect(await groups()).toEqual(lost === '请求未送达' ? [1] : [1, 2])
      })
      await wrapper.get('button').trigger('click')
      await vi.waitFor(() => expect(wrapper.text()).toContain('重跑完成'), { timeout: 4000 })
      expect(refresh).toHaveBeenCalledTimes(1)
      expect.soft(bodies).toEqual([{ operation_id: expect.any(String) }, bodies[0]])
      expect(await groups()).toEqual([1, 2])
    } finally {
      spy.mockRestore()
      wrapper.unmount()
    }
  }, 10000)
}
