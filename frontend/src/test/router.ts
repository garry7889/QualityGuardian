import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'
import SummaryView from '@/views/dashboard/SummaryView.vue'
import DetailView from '@/views/detail/DetailView.vue'

export function createTestRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments', name: 'experiments', component: () => import('@/views/ExperimentsView.vue') },
      { path: '/report', name: 'report', component: () => import('@/views/ExperimentsView.vue') },
      { path: '/', name: 'dashboard', component: SummaryView },
      {
        path: '/batches/:batchId/cases/:caseId',
        name: 'case-detail',
        component: DetailView,
      },
      { path: '/:pathMatch(.*)*', redirect: '/' },
    ],
  })
}
