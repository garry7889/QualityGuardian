// The unified runner owns the loopback server. Each test publishes its own mock runs.
import { beforeEach, expect, it, vi } from 'vitest'
import { strFromU8, unzipSync } from 'fflate'
import { mount } from '@vue/test-utils'
import { createTestRouter } from '@/test/router'
import App from '@/App.vue'
import row from '../../examples/evaluation/case.json'
import reply from '../../examples/qa/response.json'
import { loadTrends, loadSnapshot, reportUrl } from '@/api/snapshot'

const root = import.meta.env.VITE_API_BASE_URL
const live = it.skipIf(process.env.QA_R3_HTTP !== '1')
beforeEach(() => {
  expect(root).toBe('http://127.0.0.1:18011')
  expect(import.meta.env.VITE_DATA_SOURCE).toBe('http')
})

// jsdom has no canvas. Capture the actual chart options produced from HTTP data.
vi.mock('echarts/core', () => ({
  use() {},
  init: el => ({
    getZr: () => ({ on() {} }), resize() {}, dispose() {},
    setOption(option) { el.chartOption = option },
  }),
}))

async function json(path, data) {
  const res = await fetch(root + path, data && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
  expect(res.ok, path + ' HTTP ' + res.status).toBe(true)
  return res.json()
}

async function checkReport(page, id, a, b) {
  const data = await json('/experiments/' + id + '/report')
  expect(data).toMatchObject({
    experiment_id: id, common_k: 2, multi_factor_warning: true,
    baseline: { run_id: a, config: { k: 2, top_k: 3, rerank: false } },
    experiment: { run_id: b, config: { k: 3, top_k: 3, rerank: true } },
  })
  const doc = await fetch(reportUrl(id) + '.docx')
  expect(doc.status).toBe(200)
  expect(doc.headers.get('content-type')).toContain('wordprocessingml.document')
  const files = unzipSync(new Uint8Array(await doc.arrayBuffer()))
  const xml = new DOMParser().parseFromString(strFromU8(files['word/document.xml']), 'application/xml')
  expect(xml.querySelector('parsererror')).toBeNull()
  const elements = (node, name) => Array.from(node.getElementsByTagNameNS('*', name))
  const text = xml.documentElement.textContent.replace(/\s+/g, ' ')
  expect(data.change_summary).toBe('重排序、计分位置 k')
  expect(page.get('.factor').text()).toContain(data.change_summary)
  expect(text).toContain('检测到的变化 ' + data.change_summary)
  expect(strFromU8(files['word/header1.xml'])).toContain(id)
  for (const [i, run] of [data.baseline, data.experiment].entries()) {
    const config = page.findAll('.configs > div')[i].text()
    for (const value of [run.run_id, run.dataset_version_id, run.index_version, run.config.ranking_stage,
      'top-k 3', '计分 k ' + run.config.k, run.config.rerank ? '重排开' : '重排关']) {
      expect(text).toContain(value)
      expect(config).toContain(value)
    }
  }
  const wordRows = elements(xml, 'tr').slice(1)
  const rows = page.findAll('.comparison-table tbody tr')
  expect(wordRows).toHaveLength(4)
  expect(rows).toHaveLength(4)
  const metrics = ['recall', 'precision', 'faithfulness', 'relevancy']
  const labels = ['Recall@2', 'Precision@2', 'Faithfulness', 'Relevancy']
  metrics.forEach((key, i) => {
    const m = data.metrics[key]
    const scores = i < 2 ? [1, 0.5, -0.5] : [null, null, null]
    expect([m.baseline, m.experiment, m.delta]).toEqual(scores)
    expect([m.count, m.exclusions.length]).toEqual(i < 2 ? [1, 0] : [0, 1])
    const cells = [labels[i], ...scores.map(n => n == null ? '—' : n.toFixed(3))]
    expect(elements(wordRows[i], 'tc').map(c => c.textContent)).toEqual([
      ...cells, String(m.count), String(m.exclusions.length),
    ])
    expect(rows[i].findAll('th,td').slice(0, 5).map(c => c.text())).toEqual([...cells, m.count + ' 题'])
    if (i >= 2) {
      expect(m.exclusions).toEqual([{ case_id: 'Q1', reasons: {
        baseline: 'judge_disabled', experiment: 'judge_disabled',
      } }])
      expect(text).toContain(labels[i] + ' 基线裁判未运行、实验裁判未运行（1 题） Q1')
      expect(rows[i].get('details p').text()).toMatch(/Q1\s+基线：裁判未运行、实验：裁判未运行/)
    }
  })
  expect(page.findAll('.conclusions p').map(p => p.text())).toEqual(data.limits)
  expect(page.get('.conclusions strong').text()).toBe(data.conclusion)
  for (const line of [...data.limits, data.conclusion]) expect(text).toContain(line.replace(/\s+/g, ' '))
  const members = Object.keys(files).filter(name => /\.(xml|rels)$/i.test(name))
  expect(members).toContain('word/document.xml')
  for (const name of members) {
    const source = strFromU8(files[name])
    for (const raw of [row.question, reply.answer, ...reply.generation_context, 'Authorization', 'Bearer ']) {
      expect(source.includes(raw), name).toBe(false)
    }
  }
}

live('binds the common-k snapshot, retests and downloads its original report', async () => {
  const draft = await json('/datasets/import', [row])
  const version = await json('/datasets/' + draft.draft_id + '/publish', { confirm_multi_hop: true })
  async function run(k, ranking, rerank) {
    const { run_id } = await json('/runs', {
      dataset_version_id: version.dataset_version_id, k, top_k: 3, adapter:'mock', judge:false,
      responses: [{ ...reply, request_id: crypto.randomUUID(), ranked_chunk_ids: ranking,
        effective_config:{ top_k:3, rerank } }],
    })
    for (let n=0; n<100; n++) {
      if ((await json('/runs/' + run_id)).status === 'completed') return run_id
      await new Promise(resolve => setTimeout(resolve, 50))
    }
    throw Error('Q1 run did not finish')
  }
  const a = await run(2, ['A','B','C'], false)
  const b = await run(3, ['B','C','A'], true)
  const { points } = await loadTrends('all')
  expect(points.find(p => p.id === b).metrics[2]).toMatchObject({ average:null, validCount:0 })
  const report = await loadSnapshot(a,b,'all')
  expect(report.rows.map(m => m.count)).toEqual([1,1,0,0])
  expect(report.rows[0].delta).toBe(-0.5)
  expect(report.drops[0]).toMatchObject({ id:'Q1', cause:'retrieval_miss' })
  expect(report.warnings.join()).toContain('多项变化')
  const direct = await loadSnapshot(a,b,'single_hop')
  expect(direct.rows[0]).toMatchObject({ delta:null, count:0 })
  const router = createTestRouter()
  await router.push({ path:'/experiments', query:{ base:a, experiment:b, snapshot:report.snapshotId } })
  const originalObserver = globalThis.ResizeObserver
  globalThis.ResizeObserver = class {
    constructor(callback) { this.callback = callback }
    observe(el) {
      Object.defineProperty(el, 'clientWidth', { value: 640, configurable: true })
      this.callback()
    }
    disconnect() {}
  }
  let page
  try {
    page = mount(App, { global: { plugins: [router] } })
    await vi.waitFor(() => expect(page.get('.drops').text()).toContain('漏检'))
    const id = router.currentRoute.value.query.snapshot
    expect(id).toBe(report.snapshotId)
    const chart = page.get('.trend-host').element.chartOption
    const index = chart.xAxis.data.indexOf(b)
    expect(index).toBeGreaterThanOrEqual(0)
    expect(chart.series).toHaveLength(4)
    for (const series of chart.series.slice(2)) {
      expect(series.connectNulls).toBe(false)
      expect(series.data[index].value).toBeNull()
    }
    expect(page.findAll('.comparison .alert').map(p => p.text())).toContain('多项变化，无法单独归因。')
    const button = page.get('.card .actions button.btn')
    expect(button.text()).toContain('1 题')
    await button.trigger('click')
    await vi.waitFor(() => expect(page.findAll('.retest tbody tr td:last-child').map(c => c.text()))
      .toEqual(['仍退步', '仍退步']), { timeout: 5000 })
    expect(await loadSnapshot(a,b,'all',id)).toEqual(report)
    await page.get('.lab-head a').trigger('click')
    await vi.waitFor(() => expect(page.get('.conclusions').text()).toContain(report.conclusion))
    expect(router.currentRoute.value.query.snapshot).toBe(id)
    await checkReport(page, id, a, b)
    await page.get('select[aria-label="评测场景"]').setValue('single_hop')
    await vi.waitFor(() => {
      const next = router.currentRoute.value.query.snapshot
      expect(next).toBeTruthy()
      expect(next).not.toBe(id)
      expect(page.get('.comparison-table tbody tr:first-child').text()).toContain('0 题')
    })
  } finally {
    globalThis.ResizeObserver = originalObserver
    page?.unmount()
  }
}, 20000)

live('preserves linked and independent cuts from the saved JSON through the page and Word', async () => {
  const draft = await json('/datasets/import', [row])
  const { dataset_version_id } = await json('/datasets/' + draft.draft_id + '/publish', {confirm_multi_hop:true})
  async function start(top_k, k) {
    const {run_id} = await json('/runs', {
      dataset_version_id, k, top_k,
      responses: [{...reply, request_id:crypto.randomUUID(), ranked_chunk_ids:['A','B'],
        effective_config:{top_k:top_k ?? k, rerank:false}}],
    })
    await vi.waitFor(async () => expect((await json('/runs/'+run_id)).status).toBe('completed'))
    return run_id
  }
  const base = await start(3,3)
  for (const [top, k, summary, multi] of [
    [5,1,'候选数量 top-k、计分位置 k',true], [5,3,'候选数量 top-k',false],
    [3,1,'计分位置 k',false], [undefined,5,'候选数量 top-k',false],
    [3,3,'未检出已知配置差异',false],
  ]) {
    const experiment = await start(top,k)
    const {snapshotId:snapshot} = await loadSnapshot(base,experiment,'all')
    const data = await json('/experiments/' + snapshot + '/report')
    expect(data).toMatchObject({change_summary:summary, common_k:Math.min(k,3), multi_factor_warning:multi})
    const router = createTestRouter()
    await router.push({path:'/report',query:{base,experiment,snapshot}})
    const page = mount(App,{global:{plugins:[router]}})
    try {
      await vi.waitFor(() => expect(page.get('.factor').text()).toContain(summary))
      const warning = '多项变化，无法单独归因。'
      expect(page.findAll('.comparison .alert').map(p => p.text())).toEqual(data.warnings)
      expect(data.warnings.includes(warning)).toBe(multi)
      expect(page.get('.conclusions strong').text()).toBe(data.conclusion)
      const doc = await fetch(reportUrl(snapshot) + '.docx')
      const files = unzipSync(new Uint8Array(await doc.arrayBuffer()))
      const xml = strFromU8(files['word/document.xml'])
      expect(xml).toContain('检测到的变化  ' + summary)
      expect(xml.includes(warning)).toBe(multi)
      expect(xml).toContain(data.conclusion)
      expect(strFromU8(files['word/header1.xml'])).toContain(snapshot)
    } finally { page.unmount() }
  }
}, 30000)

live('opens the correct attempt even when a raw ID equals another report alias', async () => {
  const alias = 'ref-50d68acfacae4cce'
  const ids = ['custom-case', alias, 'Q1']
  const draft = await json('/datasets/import', ids.map((case_id, i) => ({
    ...row, case_id, question: row.question + ' ' + i,
  })))
  const version = await json('/datasets/' + draft.draft_id + '/publish', {confirm_multi_hop:true})
  async function start(k) {
    const {run_id} = await json('/runs', {
      dataset_version_id:version.dataset_version_id, k, top_k:3, adapter:'mock', judge:false,
      responses: ids.map(case_id => ({...reply,case_id,request_id:crypto.randomUUID(),
        ranked_chunk_ids:k === 2 ? ['A','B','C'] : ['B','C','A']})),
    })
    await vi.waitFor(async () => expect((await json('/runs/'+run_id)).status).toBe('completed'))
    return run_id
  }
  const base = await start(2), experiment = await start(3)
  const router = createTestRouter()
  await router.push({path:'/experiments',query:{base,experiment,scenario:'multi_hop',metric:'recallAtK'}})
  const page = mount(App,{global:{plugins:[router]}})
  try {
    await vi.waitFor(() => expect(page.get('.drops').text()).toContain(alias))
    const snapshot = router.currentRoute.value.query.snapshot
    async function visit(selector, index, expected) {
      for (let n=0;n<3;n++) {
        const a = page.findAll(selector)[index].findAll('a')[n]
        expect(a.attributes('href')).not.toContain('custom-case')
        expect(a.attributes('href')).not.toContain(alias)
        await a.trigger('click')
        await vi.waitFor(() => expect(page.get('.detail-view h1').text()).toBe(expected))
        expect(router.currentRoute.value.params.batchId).toBe(n===1 ? base : experiment)
        await page.get('.back-link').trigger('click')
        await vi.waitFor(() => expect(page.findAll(selector).length).toBe(3))
        expect(router.currentRoute.value.query).toMatchObject({snapshot,scenario:'multi_hop',metric:'recallAtK'})
      }
    }
    const rows = '.drops tbody tr'
    for (let i=0;i<3;i++) await visit(rows,i,ids[i])
    await page.get('.lab-head a').trigger('click')
    await vi.waitFor(() => expect(page.findAll('.example')).toHaveLength(3))
    await visit('.example',0,ids[0])
    await router.push({name:'case-detail',params:{batchId:experiment,caseId:alias},
      query:{from:'report',snapshot}})
    await vi.waitFor(() => expect(page.get('.error-card').text()).toContain('无法唯一定位'))
    expect(page.find('.detail-view h1').exists()).toBe(false)
  } finally { page.unmount() }
},20000)
