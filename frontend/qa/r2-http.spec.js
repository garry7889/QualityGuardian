// Run with python -m frontend.qa.run_http. Only the external providers and canvas are simulated.
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import App from '@/App.vue'
import { dataSourceMode } from '@/api'
import { createTestRouter } from '@/test/router'

const root = 'http://127.0.0.1:18011'
const board = process.env.QA_R2_BOARD
const pending = process.env.QA_R2_PENDING
const id = path => path.split('/').at(-1)
const detail = (path, key) => '/batches/' + id(path) + '/cases/' + key
const batches = '/api/v1/evaluation/batches/'
const keys = ['recall', 'precision', 'faithfulness', 'relevancy']
const labels = ['Recall@2', 'Precision@2', 'Faithfulness', 'Relevancy']
const groups = ['direct', 'multi_hop', 'refusal', 'coreference']
const groupLabels = ['正向问答', '多跳推理', '预期拒答', '指代消解']
const all = ['M1', 'Z0', 'T1', 'N1', 'J1', 'R1', 'R0', 'X1', 'C1']
const grouped = [['Z0', 'T1', 'N1', 'J1', 'X1'], ['M1'], ['R1', 'R0'], ['C1']]
const format = value => value == null ? '—' : value.toFixed(3)
const wait = check => vi.waitFor(check, { timeout: 5000 })

// Keep ComparisonCharts and its real option builder. jsdom has no canvas or layout.
vi.mock('@/charts/RetrievalBarChart.vue', () => ({ default: { template: '<div />' } }))
vi.mock('echarts/core', () => ({
  use() {},
  init: el => ({
    getWidth: () => 400, getHeight: () => 280,
    getZr: () => ({ on(event, listener) { if (event === 'click') el.barClick = listener } }),
    containPixel: () => true,
    convertFromPixel: (_, x) => Math.floor(x / 100),
    resize() {}, dispose() {},
    setOption(option) { el.chartOption = option },
  }),
}))

async function request(path, body) {
  const response = await fetch(root + path, body && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  expect(response.status, path).toBe(200)
  return response.json()
}

// Observe the actual component request and status without supplying a response.
async function observe(path, status, action) {
  const spy = vi.spyOn(globalThis, 'fetch')
  try {
    const result = await action()
    const calls = () => spy.mock.calls.flatMap(([url], i) => url === root + path ? [i] : [])
    await wait(() => expect(calls()).toHaveLength(1))
    const [index] = calls()
    expect((await spy.mock.results[index].value).status, path).toBe(status)
    return result
  } finally {
    spy.mockRestore()
  }
}

async function open(path, ready = '.radar') {
  const router = createTestRouter()
  await router.push(path)
  const page = mount(App, { global: { plugins: [router] } })
  await wait(() => expect(page.find(ready).exists(), page.text()).toBe(true))
  return { page, router }
}

const rows = page => page.findAll('.case-id').map(el => el.text())
const dashboard = path => '/?batch=' + id(path)
const search = page => page.get('input[type="search"]')
async function filter(page, label, value) {
  const field = page.findAll('.filter-field').find(el => el.get('span').text() === label)
  await field.get('select').setValue(value)
  await flushPromises()
}

function checkAxes(page, means, counts) {
  const radar = page.get('.radar').element.chartOption
  expect(radar.radar.indicator.map(axis => axis.name)).toEqual(
    labels.map((label, i) => label + '\n' + format(means[i]) + ' · ' + counts[i] + '题'),
  )
  const table = page.findAll('.metric-data-row')
  expect(table.map(row => Number(row.get('.num').text()))).toEqual(counts)
  if (!means.includes(null)) {
    expect(radar.series[0].data).toEqual([{ value: means }])
    expect(radar.graphic).toHaveLength(0)
  } else {
    expect(radar.series[0].data).toEqual([])
    // Top, left, bottom, right. Missing axes have no point, a real zero is at the centre.
    const directions = [[0, -1], [-1, 0], [0, 1], [1, 0]]
    const points = means.flatMap((v, i) => v == null ? [] : [directions[i].map(d => d * v)])
    expect(radar.graphic).toHaveLength(points.length)
    radar.graphic.forEach(({ shape: { cx, cy } }, i) => {
      expect((cx - 200) / radar.radar.radius).toBeCloseTo(points[i][0])
      expect((cy - 140) / radar.radar.radius).toBeCloseTo(points[i][1])
    })
  }
}

function checkMetrics(page, metrics) {
  checkAxes(page, keys.map(k => metrics[k].mean), keys.map(k => metrics[k].valid))
}

enableAutoUnmount(afterEach)
describe.skipIf(!board || !pending)('R2 HTTP', () => {
  const original = globalThis.ResizeObserver
  let summary

  beforeAll(async () => {
    expect(dataSourceMode).toBe('http')
    expect(import.meta.env.VITE_API_BASE_URL).toBe(root)
    globalThis.ResizeObserver = class {
      constructor(callback) { this.callback = callback }
      observe(el) {
        Object.defineProperty(el, 'clientWidth', { value: 400 })
        this.callback()
      }
      disconnect() {}
    }
    summary = await request(board)
    const batch = await request(batches + id(board))
    for (const key of ['radar', 'metrics', 'scenarios']) expect(batch[key]).toEqual(summary[key])
  })
  afterAll(() => { globalThis.ResizeObserver = original })

  it('US26 样本量、分位、实际零分和筛选后空分母', async () => {
    const path = process.env.QA_US26
    const { page } = await open(dashboard(path))
    const api = (await request(path)).business_metrics
    const panel = page.get('.business')
    const field = key => panel.get('[data-metric="' + key + '"]')
    expect(field('first').text()).toContain('850 ms')
    expect(field('first').text()).toContain('未采集 49')
    expect(panel.text()).toContain('模拟回放 · 正常结束 50/50 题 · 覆盖率 100%')
    expect(panel.text()).toContain('总耗时 P50 2000 ms，P95 2000 ms')
    expect(panel.text()).toContain('空引用 47 题，其中作答缺引 35 题')
    for (const key of ['answer', 'citation', 'refusal']) {
      const { value, numerator, denominator } = api[key + '_accuracy']
      expect(field(key).get('strong').text()).toBe(value * 100 + '%')
      expect(field(key).text()).toContain(numerator + '/' + denominator)
    }
    expect(panel.text()).toContain('可答题误拒率 5%（2/40）')
    await search(page).setValue('U37')
    await flushPromises()
    expect(field('answer').get('strong').text()).toBe('0%')
    expect(field('answer').text()).toContain('0/1')
    for (const key of ['refusal', 'citation', 'first']) {
      expect(field(key).get('strong').text()).toBe('无数据')
    }
    await search(page).setValue('U41')
    await flushPromises()
    expect(field('refusal').get('strong').text()).toBe('100%')
    expect(field('answer').get('strong').text()).toBe('无数据')
  })

  it('US26 未核验样本不显示零分', async () => {
    const { page } = await open(dashboard(board))
    expect(page.get('.business [data-metric="answer"] strong').text()).toBe('待核验')
    expect(page.get('.business [data-metric="first"] strong').text()).toBe('无数据')
    expect(page.get('.business').text()).toContain('排除 missing_fixture × 1')
    expect(page.get('.business').text()).toContain('排除 multi_turn_unsupported × 1')
  })

  it('R2-F01 四轴、有效零分与缺轴', async () => {
    const { page } = await open(dashboard(board))
    expect(page.get('#comparison').text()).toContain('无基线')
    expect(summary.radar.map(axis => axis.metric)).toEqual(keys)
    expect(summary.radar.map(axis => axis.mean)).toEqual([0.625, 0.375, 2 / 3, 4.5 / 7])
    expect(summary.radar.map(axis => axis.valid)).toEqual([4, 4, 3, 7])
    checkAxes(page, summary.radar.map(a => a.mean), summary.radar.map(a => a.valid))
    checkMetrics(page, summary.metrics)
    for (const [key, means, state] of [
      ['Z0', [0, 0, 1, 0], '0.000'],
      ['N1', [null, null, null, 1], '数据缺失'],
      ['J1', [1, 0.5, null, 1], '评分失败'],
      ['R0', [null, null, null, 0], '待补充上下文'],
      ['X1', [null, null, null, null], '未评分'],
    ]) {
      await search(page).setValue(key)
      await flushPromises()
      expect(rows(page)).toEqual([key])
      expect(page.get('.case-table').text()).toContain(state)
      if (key === 'N1') expect(page.get('.case-table').text()).toContain('不适用')
      checkAxes(page, means, means.map(v => Number(v !== null)))
    }
  })

  it('R2-F02 四组柱值、点击与取消', async () => {
    const { page } = await open(dashboard(board))
    const bars = () => page.get('.bars').element.chartOption
    expect(bars().xAxis.data).toEqual(groupLabels)
    expect(bars().series.map(s => s.name)).toEqual(labels)
    const whole = keys.map(k => groups.map(g => summary.scenarios[g].metrics[k].mean))
    for (const [i, group] of groups.entries()) {
      const button = page.findAll('.group-links button')[i]
      const { total, metrics } = summary.scenarios[group]
      expect(button.text()).toContain(groupLabels[i] + ' · ' + total + ' 题')
      const tooltip = bars().tooltip.formatter([{ dataIndex: i }])
      keys.forEach((key, axis) => {
        const { mean, valid } = metrics[key]
        expect(tooltip).toContain(labels[axis] + '　' + format(mean) + ' · 有效 ' + valid + ' 题')
      })
      expect(bars().series.map(s => s.data)).toEqual(whole)
      // Simulate the centre of a category in a 400px chart, then clear using the page button.
      page.get('.bars').element.barClick({ offsetX: i * 100 + 50, offsetY: 100 })
      await flushPromises()
      expect(button.attributes('aria-pressed')).toBe('true')
      expect(rows(page)).toEqual(grouped[i])
      checkMetrics(page, metrics)
      expect(bars().series.map(s => s.data)).toEqual(whole.map(row => row.map((v, j) => i === j ? v : null)))
      await button.trigger('click')
      await flushPromises()
      expect(rows(page)).toEqual(all)
      checkMetrics(page, summary.metrics)
      expect(bars().series.map(s => s.data)).toEqual(whole)
    }
  })

  it('R2-F03 低分边界、失败与拒答交集', async () => {
    const { page } = await open(dashboard(board))
    const edge = summary.cases.find(row => row.case_id === 'M1')
    expect(keys.map(key => edge.scores[key].value)).toEqual([0.5, 0.5, 0.5, 0.5])
    await filter(page, '质量筛选', 'low')
    expect(rows(page)).toEqual(['Z0', 'R0'])
    await filter(page, '场景', 'refusal')
    await filter(page, '拒答口径', 'mismatch')
    expect(rows(page)).toEqual(['R0'])
    await filter(page, '拒答口径', 'actual')
    expect(rows(page)).toEqual([])
    await filter(page, '质量筛选', 'failed')
    expect(rows(page)).toEqual(['R1'])
    await filter(page, '拒答口径', 'all')
    await filter(page, '场景', 'single_hop')
    expect(rows(page)).toEqual(['J1', 'X1'])
    await filter(page, '实际状态', 'error')
    expect(rows(page)).toEqual(['X1'])
  })

  it('R2-F04 事实定位、相关性与工具配对', async () => {
    for (const [key, relevance, values, exclusion] of [
      ['M1', 0.5, [0.5, 1, 0.5], null],
      ['T1', 1, [0.5, null, null], 'http_502'],
      ['R0', 0, [null, null, null], 'context_missing'],
    ]) {
      const raw = await request(board + '/cases/' + key)
      const { page } = await open(detail(board, key), '.judgment')
      expect(raw.judge.relevancy.value).toBe(relevance)
      expect(page.findAll('.generation-tile > strong')[1].text()).toBe(format(relevance))
      expect(page.get('.judgment').text()).toContain(raw.judge.relevancy.reason)
      const tool = raw.ragas
      expect([tool.custom, tool.value, tool.delta]).toEqual(values)
      expect(page.findAll('.generation-tile > strong')[0].text()).toBe(
        tool.custom == null ? '待补充上下文' : format(tool.custom),
      )
      expect(tool.version).toBe(raw.judge_config.ragas_version)
      expect(page.get('.ragas small').text()).toContain(tool.version)
      expect(page.findAll('.ragas .values strong').map(el => el.text())).toEqual(values.map(format))
      expect(tool.exclusion).toBe(exclusion)
      if (exclusion) expect(page.get('.ragas p').text()).toContain('未配对 · ' + exclusion)
      else expect(page.find('.ragas p').exists()).toBe(false)
      if (key === 'R0') continue
      const facts = raw.judge.faithfulness.facts
      expect(facts.map(f => f.supported)).toEqual([true, false])
      expect(page.get('.judgment').text()).toContain(raw.judge.faithfulness.reason)
      const lines = page.findAll('.fact')
      expect(lines).toHaveLength(2)
      for (const [i, fact] of facts.entries()) {
        expect(lines[i].text()).toContain(fact.statement)
        expect(lines[i].get('b').text()).toBe(fact.supported ? '有依据' : '无依据')
        expect(lines[i].find('.locate').exists()).toBe(fact.supported)
      }
      const { quote, context_index: index } = facts[0]
      expect(index).toBe(key === 'M1' ? 1 : 0)
      expect(quote).toBe('每 90 天维护一次')
      expect(lines[0].get('button').text()).toContain(quote)
      await lines[0].get('button').trigger('click')
      const located = page.get('.context-line.located')
      expect(located.attributes('id')).toBe('context-' + index)
      const context = raw.response.generation_context[index]
      expect(located.element.textContent).toContain(context)
      if (key === 'M1') expect(context).toContain('每\n  90\t天')
      else expect(context).toContain(quote)
      expect(context.replace(/\s+/g, ' ')).toContain(quote)
    }
  })

  it('R2-F05 待核验、仅重跑失败题与旧页面冲突', async () => {
    const path = pending + '/cases/WAIT'
    const prior = await request(path)
    expect(prior.status).toBe('pending_check')
    const { page } = await observe(batches + id(pending), 409,
      () => open(dashboard(pending), '.error-card'))
    expect(page.get('.error-card').text()).toContain('存在待核验请求（WAIT）')
    expect(page.find('.retry button').exists()).toBe(false)
    const resolved = await request(path + '/resolve', {
      request_id: prior.request_id, decision: 'not_received', evidence_ref: 'synthetic-check',
    })
    expect(resolved.status).toBe('failed')
    await page.get('.error-card button').trigger('click')
    await wait(() => expect(page.get('.retry button').text()).toContain('整批 1 题'))
    const three = ['WAIT', 'KEEP', 'SKIP']
    expect(rows(page)).toEqual(three)
    const { page: stale } = await open(dashboard(pending))
    const retry = view => view.get('.retry button').trigger('click')
    await observe(pending + '/retry', 202, () => retry(page))
    await wait(() => expect(page.get('.retry').text()).toContain('重跑完成，最终失败 0 题'))
    expect(page.get('.retry').text()).toContain('WAIT · 第 2 组尝试')
    expect(rows(page)).toEqual(three)
    expect(page.find('.retry button').exists()).toBe(false)
    await observe(pending + '/retry', 409, () => retry(stale))
    await wait(() => expect(stale.get('.retry').text()).toContain('没有可重跑的最终失败题'))
    const run = await request(pending)
    expect(run).toMatchObject({ total: 3, processed: 3, succeeded: 2, failed: 0, skipped: 1, pending: 0 })
    expect(run.metrics.recall.valid).toBe(2)
    expect(page.get('.business [data-metric="first"] strong').text()).toBe('无数据')
    expect(page.get('.business').text()).toContain('总耗时 P50 850 ms，P95 850 ms（有效 2')
    expect(page.get('.business').text()).toContain('正常结束 2/3 题')
    expect(page.get('.business').text()).not.toContain('模拟回放')
    for (const key of ['KEEP', 'SKIP']) {
      expect((await request(pending + '/cases/' + key)).attempts).toHaveLength(1)
    }
    const { attempts } = await request(path)
    expect(attempts.map(a => [a.group_no, a.sequence])).toEqual([[1, 1], [2, 1]])
    expect(attempts[0].request_id).toBe(prior.request_id)
    expect(attempts[1].request_id).not.toBe(prior.request_id)
    await page.get('[aria-label="查看 WAIT 逐题明细"]').trigger('click')
    await wait(() => expect(page.findAll('.attempts > div')).toHaveLength(2))
    const history = page.findAll('.attempts > div')
    for (const [i, attempt] of attempts.entries()) {
      expect(history[i].text()).toContain('第 ' + (i + 1) + ' 组 · 第 1 次')
      expect(history[i].get('code').text()).toBe(attempt.request_id)
      const elapsed = Date.parse(attempt.finished_at) - Date.parse(attempt.started_at)
      expect(history[i].get('span').text()).toBe(elapsed + ' ms')
    }
    expect(history[0].get('b').text()).toBe('失败')
    expect(history[0].text()).toContain('原始异常 · pending_check')
    expect(history[0].text()).toContain('核验 · 确认未受理')
    expect(history[1].get('b').text()).toBe('已回答')
  }, 15000)

  it('R2-F06 连续复核、刷新回查与旧修订拒写', async () => {
    const path = board + '/cases/M1'
    const before = await request(path)
    const ref = before.score_refs.faithfulness
    const reviews = async () => (await request('/reviews?score_id=' + ref.score_id)).items
    const load = async () => {
      const { page } = await open(detail(board, 'M1'), '.judgment')
      await wait(() => expect(page.get('textarea').element.disabled).toBe(false))
      return page
    }
    const submit = async (page, conclusion, note, status) => {
      await page.get('[aria-label="复核结论"]').setValue(conclusion)
      await page.get('textarea').setValue(note)
      await observe('/reviews', status, () => page.get('form').trigger('submit'))
      await wait(() => expect(page.get('textarea').element.disabled).toBe(false))
    }
    const first = await load()
    const initial = first.get('.generation-grid').text()
    const notes = [['不同意', '请再核对第二段'], ['同意', '第二段没有免检依据']]
    for (const [i, [conclusion, note]] of notes.entries()) {
      await submit(first, conclusion, note, 201)
      expect(first.findAll('.record')).toHaveLength(i + 1)
      expect(first.get('.generation-grid').text()).toBe(initial)
    }
    first.unmount()
    const page = await load()
    const saved = await reviews()
    expect(saved.map(r => [r.conclusion, r.note])).toEqual(notes)
    expect(new Set(saved.map(r => r.review_id)).size).toBe(2)
    const records = page.findAll('.record')
    expect(records).toHaveLength(2)
    for (const [i, r] of saved.entries()) {
      expect(r).toMatchObject(ref)
      expect(records[i].get('b').text()).toBe('#' + r.review_id + ' · ' + r.conclusion)
      expect(records[i].text()).toContain(r.note)
    }
    const after = await request(path)
    expect(after.reviews).toEqual(saved)
    for (const key of ['score_refs', 'scores', 'judge', 'ragas']) expect(after[key]).toEqual(before[key])
    expect(page.get('.generation-grid').text()).toBe(initial)
    const newer = await request('/__qa/advance-revision', {})
    expect(newer.revision).toBe(ref.revision + 1)
    await submit(page, '不同意', '旧页面不得写入', 409)
    expect(page.get('.judgment [role="alert"]').text()).toContain('评分版本已更新，请刷新明细后重试')
    expect(await reviews()).toEqual(saved)
    expect(page.findAll('.record')).toHaveLength(2)
    await page.get('.judgment [role="alert"] button').trigger('click')
    await wait(() => expect(page.get('[aria-label="复核指标"]').text()).toContain('Faithfulness · v2'))
    expect((await request(path)).score_refs.faithfulness).toEqual(newer)
    expect(page.get('.generation-grid').text()).toBe(initial)
  }, 15000)

  it('R2-F07 组合筛选进入明细再返回', async () => {
    const { page, router } = await open(dashboard(board))
    const fields = [
      ['场景', 'refusal'], ['实际状态', 'refused'], ['拒答口径', 'actual'],
      ['上下文', 'pending'], ['质量筛选', 'failed'],
    ]
    for (const [label, value] of fields) await filter(page, label, value)
    await search(page).setValue('额定功率')
    await flushPromises()
    const query = {
      batch: id(board), scenario: 'refusal', status: 'refused', refusal: 'actual',
      context: 'pending', quality: 'failed', q: '额定功率',
    }
    function checkList() {
      expect(router.currentRoute.value.query).toEqual(query)
      expect(page.get('#batch-select').element.value).toBe(id(board))
      expect(page.findAll('.filter-field select').map(s => s.element.value)).toEqual(fields.map(f => f[1]))
      expect(search(page).element.value).toBe(query.q)
      expect(rows(page)).toEqual(['R1'])
      checkAxes(page, [null, null, null, 1], [0, 0, 0, 1])
      const bars = page.get('.bars').element.chartOption
      expect(bars.series.map(s => s.data[2])).toEqual([null, null, null, 1])
      expect(page.findAll('.group-links button')[2].text()).toContain('Relevancy 1.000 有效 1 题')
    }
    checkList()
    await page.get('.open-button').trigger('click')
    await wait(() => expect(page.find('.judgment').exists()).toBe(true))
    expect(router.currentRoute.value.path).toBe(detail(board, 'R1'))
    await page.get('.back-link').trigger('click')
    await wait(() => expect(page.find('.radar').exists()).toBe(true))
    checkList()
  })

  it('R2-F08 整批、低分子集与清空筛选', async () => {
    const { page } = await open(dashboard(board))
    function checkScope(filtered) {
      expect(page.get('.scope-tag').text()).toBe(filtered ? '当前筛选子集' : '整批汇总')
      expect(page.get('.scope-desc').text()).toContain(filtered ? '2 题，不代表整批总分' : '未筛选')
      expect(page.get('.list-note').text()).toContain(filtered ? '2 / 9 题' : '9 / 9 题')
      expect(page.get('.meta-included').text()).toBe(filtered ? '单轮纳入 2 题' : '单轮纳入 8 题')
      expect(page.get('.kpi-slot-valid .kpi-value').text()).toBe(filtered ? '1' : '4')
      expect(page.findAll('.mean-value').map(el => el.text())).toEqual(
        filtered ? ['0.000', '0.000', '1.000', '0.000'] : ['0.625', '0.375', '0.667', '0.643'],
      )
      if (filtered) checkAxes(page, [0, 0, 1, 0], [1, 1, 1, 2])
      else checkMetrics(page, summary.metrics)
    }
    checkScope(false)
    await filter(page, '质量筛选', 'low')
    checkScope(true)
    await page.get('.scope-reset').trigger('click')
    await flushPromises()
    expect(rows(page)).toEqual(all)
    checkScope(false)
  })
})
