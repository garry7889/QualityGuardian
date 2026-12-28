import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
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
    expect(text).toContain('Faithfulness')
    expect(text).toContain('Relevancy')
    expect(text).toContain('原文回查')
    expect(wrapper.find('.source-mark').text()).toBe('QG-1 属于甲类设备。')
  })

  it('shows pending-context as a distinct transitional state', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-PEND')
    const text = wrapper.text()

    expect(text).toContain('待补充上下文（忠实度暂不可评）')
    expect(text).toContain('待补充上下文')
    expect(text).toContain('暂不可评')
  })

  it('shows the unsupported multi-turn notice instead of a zero', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-MULTI')
    const text = wrapper.text()

    expect(text).toContain('当前接口暂不支持多轮')
    expect(text).toContain('多轮单列')
    expect(text).toContain('不进入单轮总分')
  })

  it('shows missing ranking data as a distinct state', async () => {
    const { wrapper } = await mountDetail('/batches/R1-STATES-001/cases/S-MISS')
    const text = wrapper.text()

    expect(text).toContain('检索排名数据缺失')
    expect(text).toContain('数据缺失')
    expect(text).toContain('上游没有返回排名')
  })
})
