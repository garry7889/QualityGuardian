import { createRouter, createWebHistory } from 'vue-router'
import SummaryView from '@/views/dashboard/SummaryView.vue'
import DetailView from '@/views/detail/DetailView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/experiments', name: 'experiments', component: () => import('@/views/ExperimentsView.vue') },
    { path: '/report', name: 'report', component: () => import('@/views/ExperimentsView.vue') },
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
  scrollBehavior(to, from) {
    if (to.hash === '#comparison' || to.hash === '#cases') return { el: to.hash, top: 76 }
    if (to.path === from.path && to.query.batch === from.query.batch && !from.hash) return false
    return { top: 0 }
  },
})

export default router
