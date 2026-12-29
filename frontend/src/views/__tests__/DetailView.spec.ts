import type { EvaluationCase } from '@/domain/types'
import { flushPromises, mount } from '@vue/test-utils'
import { qualityApi } from '@/api'
import { sampleQualityApi } from '@/api/sampleData'
import { describe, expect, it, vi } from 'vitest'
import DetailView from '@/views/detail/DetailView.vue'
import { createTestRouter } from '@/test/router'

async function mountDetail(path: string) {
  const router = createTestRouter()
  await router.push(path)
  await router.isReady()
  const wrapper = mount(DetailView, { global: { plugins: [router] } })
  await flushPromises()
  await flushPromises()
  return { wrapper, router }
}

async function mountVariant(caseId: string, change: (item: EvaluationCase) => void) {
  const batch = structuredClone(await sampleQualityApi.getBatch('R1-STATES-001'))
  const item = batch.cases.find(entry => entry.caseId === caseId)
  if (!item) throw new Error(caseId)
  change(item)
  const spy = vi.spyOn(qualityApi, 'getBatch').mockResolvedValueOnce(batch)
  try {
    return await mountDetail('/batches/R1-STATES-001/cases/' + caseId)
  } finally {
    spy.mockRestore()
  }
}

describe('R1 per-question detail', () => {
  it('shows Q1 evidence, fractions, hit/missed chunks and unscored generation', async () => {
    const { wrapper } = await mountDetail('/batches/R1-Q1-001/cases/Q1')
    const text = wrapper.text()

    expect(text).toContain('Q1')
    expect(text).toContain('QG-1 属于哪一类设备，多久维护一次？')
    expect(text).toContain('QG-1 属于甲类设备，每 90 天维护一次。')
    expect(text).toContain('甲类设备每 90 天维护一次，但无法确认 QG-1 的类别。')
    expect(text).toContain('Recall@3')
    expect(text).toContain('0.500')
    expect(text).toContain('1/2')
    expect(text).toContain('Precision@3')
    expect(text).toContain('0.333')
    expect(text).toContain('1/3')
    expect(text).toContain('命中块 B')
    expect(text).toContain('遗漏块 A')
    expect(text).toContain('重复块 B')
    expect(text).toContain('未评分')
    expect(text).not.toContain('judge_disabled')
    expect(text).toContain('Faithfulness')
    expect(text).toContain('Relevancy')
    expect(text).toContain('原文回查')
    expect(wrapper.find('.source-mark').text()).toBe('QG-1 属于甲类设备。')
  })

  it('shows expected refusal as not applicable without an effective zero', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-NA')
    const text = wrapper.text()

    expect(text).toContain('预期无证据拒答，检索排名不适用')
    expect(text).toContain('已拒答')
    expect(wrapper.get('.context-card').text()).toContain('待补充上下文（忠实度暂不可评）')
    expect(text).toContain('预期意图：')
    expect(text).not.toContain('0/3')
    expect(text).not.toContain('空排名，按约定计为有效 0 分')
  })

  it('keeps valid zero distinct from not-applicable refusal', async () => {
    const { wrapper } = await mountDetail('/batches/R1-ZERO-001/cases/Z-ZERO')
    const text = wrapper.text()

    expect(text).toContain('0.000')
    expect(text).toContain('0/3')
    expect(text).toContain('空排名，按约定计为有效 0 分')
  })

  it('shows pending context only on faithfulness; relevance stays unscored', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-PEND')
    const text = wrapper.text()
    const tiles = wrapper.findAll('.generation-tile')

    expect(text).toContain('待补充上下文（忠实度暂不可评）')
    expect(text).toContain('待补充上下文')
    expect(text).not.toContain('judge_disabled')
    expect(tiles).toHaveLength(2)
    expect(tiles[0].text()).toContain('待补充上下文')
    expect(tiles[1].text()).toContain('未评分')
    expect(tiles[1].text()).not.toContain('待补充上下文')
  })

  it('shows the unsupported multi-turn notice instead of an answered badge', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-MULTI')
    const text = wrapper.text()

    expect(text).toContain('当前接口暂不支持多轮')
    expect(text).toContain('多轮单列')
    expect(text).toContain('不进入单轮总分')
    expect(wrapper.find('.qa-card .status-badge').text()).toBe('当前接口暂不支持多轮')
  })

  it('shows missing ranking data as a distinct state', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-MISS')
    const text = wrapper.text()

    expect(text).toContain('检索排名数据缺失')
    expect(text).toContain('数据缺失')
    expect(text).toContain('上游没有返回排名')
  })

  it('shows execution failure and does not present the question as answered', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-ERROR')
    const text = wrapper.text()

    expect(text).toContain('执行失败')
    expect(text).toContain('index_version_mismatch')
    expect(text).toContain('评分失败')
    expect(wrapper.find('.qa-card .status-badge').text()).toBe('执行失败')
  })

  it.each(['S-ERROR', 'S-MULTI'])('does not invent a reply for %s', async id => {
    const { wrapper } = await mountVariant(id, item => {
      item.expectedRefusal = true
    })
    expect(wrapper.text()).not.toContain('拒答预期与实际不一致')
    expect(wrapper.text()).not.toContain('实际返回了回答')
    expect(wrapper.text()).not.toContain('预期无证据拒答，检索指标不适用')
  })

  it.each([false, null])('reports empty references as anomalous for intent %s', async intent => {
    const { wrapper } = await mountVariant('S-PEND', item => {
      item.expectedRefusal = intent
      item.referenceChunkIds = []
      item.dataWarning = intent === null ? 'missing_scenario' : 'answerable_without_references'
    })
    expect(wrapper.text()).toContain('参考块为空（数据异常）')
    expect(wrapper.text()).not.toContain('预期无证据拒答，无参考块')
  })

  it('does not mark evidence when retrieval is not applicable', async () => {
    const { wrapper } = await mountVariant('S-NA', item => {
      item.dataWarning = 'refusal_with_references'
      item.referenceChunkIds = ['A']
      item.response.rankedChunkIds = ['A']
    })
    expect(wrapper.get('.chunk-card .status-badge').text()).toBe('不适用')
    expect(wrapper.get('.ranking-row .status-badge').text()).toBe('不适用')
    expect(wrapper.find('.evidence-chip').exists()).toBe(false)
  })

  it('labels a reference outside the cutoff only as excluded', async () => {
    const { wrapper } = await mountVariant('S-PEND', item => {
      item.referenceChunkIds = ['A', 'B']
      item.response.rankedChunkIds = ['B', 'C', 'B', 'A']
    })
    expect(wrapper.text()).toContain('遗漏块 A')
    const fourth = wrapper.findAll('.ranking-row')[3]
    expect(fourth.text()).toContain('超出 k（未计入）')
    expect(fourth.text()).not.toContain('命中')
  })
})
