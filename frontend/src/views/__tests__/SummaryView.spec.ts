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

    expect(cards).toHaveLength(6)
    expect(cards[0].text()).toContain('1')
    expect(cards[1].text()).toContain('0.500')
    expect(cards[2].text()).toContain('0.333')
    expect(cards[3].text()).toContain('2')
    expect(cards[4].text()).toContain('实际拒答')
    expect(cards[4].text()).toContain('0')
    expect(cards[5].text()).toContain('预期拒答')
    expect(cards[5].text()).toContain('0')
    expect(wrapper.text()).toContain('R1-Q1-001')
    expect(wrapper.text()).toContain('q1-offline-v1')
    expect(wrapper.text()).toContain('mock-v1')
    expect(wrapper.text()).toContain('Recall@3')
    expect(wrapper.text()).toContain('Precision@3')
    expect(wrapper.text()).toContain('Q1')
    expect(wrapper.text()).toContain('未评分')
    const scope = wrapper.find('.scope-banner')
    expect(scope.text()).toContain('整批汇总')
    expect(scope.text()).not.toContain('当前筛选子集')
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

  it('labels filtered KPI as a subset instead of the whole batch', async () => {
    const { wrapper } = await mountSummary('/?batch=R1-STATES-001&scenario=coreference')
    const scope = wrapper.find('.scope-banner')

    expect(scope.text()).toContain('当前筛选子集')
    expect(scope.text()).toContain('不代表整批总分')
    expect(scope.classes()).toContain('is-filtered')
  })

  it('counts and filters expected and actual refusal separately', async () => {
    const { wrapper } = await mountSummary('/?batch=R1-REFUSAL-001')
    const cards = wrapper.findAll('.kpi-card')

    expect(cards[4].text()).toContain('2')
    expect(cards[5].text()).toContain('2')
    expect(wrapper.text()).toContain('R-ANSWER-REFUSED')
    expect(wrapper.text()).toContain('R-REFUSAL-ANSWERED')

    const filtered = await mountSummary('/?batch=R1-REFUSAL-001&refusal=expected')
    const filteredCards = filtered.wrapper.findAll('.kpi-card')
    const rows = filtered.wrapper.findAll('.case-table tbody tr')

    expect(rows).toHaveLength(2)
    expect(filteredCards[4].text()).toContain('1')
    expect(filteredCards[5].text()).toContain('2')
  })
})
