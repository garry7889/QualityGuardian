import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import SummaryView from '@/views/dashboard/SummaryView.vue'
import { createTestRouter } from '@/test/router'

vi.mock('@/charts/RetrievalBarChart.vue', () => ({
  default: {
    name: 'RetrievalBarChart',
    template: '<div class="chart-stub">chart</div>',
  },
}))

async function mountSummary(path: string) {
  const router = createTestRouter()
  await router.push(path)
  await router.isReady()
  const wrapper = mount(SummaryView, { global: { plugins: [router] } })
  await flushPromises()
  await flushPromises()
  return { wrapper, router }
}

describe('R1 summary view', () => {
  it('shows Q1 batch metadata, retrieval means and unscored generation count', async () => {
    const { wrapper } = await mountSummary('/?batch=R1-Q1-001')
    const cards = wrapper.findAll('.kpi-card')

    expect(cards).toHaveLength(5)
    expect(cards[0].text()).toContain('1')
    expect(cards[1].text()).toContain('0.500')
    expect(cards[2].text()).toContain('0.333')
    expect(cards[3].text()).toContain('2')
    expect(wrapper.text()).toContain('R1-Q1-001')
    expect(wrapper.text()).toContain('q1-offline-v1')
    expect(wrapper.text()).toContain('mock-v1')
    expect(wrapper.text()).toContain('Recall@3')
    expect(wrapper.text()).toContain('Precision@3')
    expect(wrapper.text()).toContain('Q1')
    expect(wrapper.text()).toContain('未评分')
  })

  it('renders no data, not zero, when no retrieval question is valid', async () => {
    const { wrapper } = await mountSummary('/?batch=R1-NO-VALID-001')
    const cards = wrapper.findAll('.kpi-card')

    expect(cards[1].text()).toContain('无数据')
    expect(cards[2].text()).toContain('无数据')
    expect(cards[1].text()).not.toContain('0.000')
    expect(cards[2].text()).not.toContain('0.000')
    expect(wrapper.text()).toContain('数据缺失')
    expect(wrapper.text()).toContain('不适用')
  })

  it('keeps a valid zero visible as 0', async () => {
    const { wrapper } = await mountSummary('/?batch=R1-ZERO-001')
    const cards = wrapper.findAll('.kpi-card')

    expect(cards[1].text()).toContain('0.000')
    expect(cards[2].text()).toContain('0.000')
    expect(cards[1].text()).not.toContain('无数据')
    expect(cards[2].text()).not.toContain('无数据')
  })
})
