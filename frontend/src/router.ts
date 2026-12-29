import { createRouter, createWebHistory } from 'vue-router'
import SummaryView from '@/views/dashboard/SummaryView.vue'
import DetailView from '@/views/detail/DetailView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'dashboard',
      component: SummaryView,
    },
    {
      path: '/batches/:batchId/cases/:caseId',
      name: 'case-detail',
      component: DetailView,
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
  scrollBehavior() {
    return { top: 0 }
  },
})

export default router
