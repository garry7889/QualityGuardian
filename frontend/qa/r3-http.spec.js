// Only run on a disposable local #45 database. All runs created here use mock replies, no judge.
import { expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createTestRouter } from '@/test/router'
import App from '@/App.vue'
import row from '../../examples/evaluation/case.json'
import reply from '../../examples/qa/response.json'
import { loadTrends, loadSnapshot, reportUrl } from '@/api/snapshot'
import { retest } from '@/api/experiments'

const root = import.meta.env.VITE_API_BASE_URL
async function json(path, data) {
  const res = await fetch(root + path, data && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
  expect(res.ok, path + ' HTTP ' + res.status).toBe(true)
  return res.json()
}

it.skipIf(process.env.QA_R3_HTTP !== '1')('binds the common-k snapshot, retests and downloads its original report', async () => {
  expect(root).toBe('http://127.0.0.1:18425')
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
  const test = await retest(false,a,b,report.drops,'all',report.snapshotId)
  expect(test.changes.map(c => c.verdict)).toEqual(['仍退步','仍退步'])
  expect(await loadSnapshot(a,b,'all',report.snapshotId)).toEqual(report)
  const direct = await loadSnapshot(a,b,'single_hop')
  expect(direct.rows[0]).toMatchObject({ delta:null, count:0 })
  const doc = await fetch(reportUrl(report.snapshotId) + '.docx')
  expect(doc.headers.get('content-type')).toContain('wordprocessingml.document')
  expect(Array.from(new Uint8Array(await doc.arrayBuffer()).slice(0,4))).toEqual([80,75,3,4])
  const router = createTestRouter()
  await router.push({ path:'/experiments', query:{ base:a, experiment:b } })
  const page = mount(App, { global: { plugins: [router] } })
  try {
    await vi.waitFor(() => expect(page.get('.drops').text()).toContain('漏检'))
    const id = router.currentRoute.value.query.snapshot
    expect(id).toBeTruthy()
    await page.get('.lab-head a').trigger('click')
    await vi.waitFor(() => expect(page.get('.conclusions').text()).toContain(report.conclusion))
    expect(router.currentRoute.value.query.snapshot).toBe(id)
    await page.get('select[aria-label="评测场景"]').setValue('single_hop')
    await vi.waitFor(() => {
      const next = router.currentRoute.value.query.snapshot
      expect(next).toBeTruthy()
      expect(next).not.toBe(id)
      expect(page.get('.comparison-table tbody tr:first-child').text()).toContain('0 题')
    })
  } finally { page.unmount() }
}, 20000)
