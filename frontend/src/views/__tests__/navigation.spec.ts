import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import App from '@/App.vue'
import { createTestRouter } from '@/test/router'

vi.mock('@/charts/RetrievalBarChart.vue', () => ({
  default: {
    name: 'RetrievalBarChart',
    template: '<div class="chart-stub">chart</div>',
  },
}))

const filteredPath = '/?batch=R1-Q1-001&scenario=multi_hop&status=answered&q=QG-1'

describe('R1 summary/detail navigation', () => {
  it('preserves the batch and filters when returning from detail', async () => {
    const router = createTestRouter()
    await router.push(filteredPath)
    await router.isReady()
    const wrapper = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    await flushPromises()

    await wrapper.find('.open-button').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('case-detail')

    const back = wrapper.find('.back-link')
    expect(back.exists()).toBe(true)
    await back.trigger('click')
    await flushPromises()
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('dashboard')
    expect(router.currentRoute.value.query).toEqual({
      batch: 'R1-Q1-001',
      scenario: 'multi_hop',
      status: 'answered',
      q: 'QG-1',
    })
  })
})
