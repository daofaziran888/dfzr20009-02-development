import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import ScheduleBoard from '@/views/ScheduleBoard.vue'
import FundingView from '@/views/FundingView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/schedule-board', name: 'schedule-board', component: ScheduleBoard },
    { path: '/funding', name: 'funding', component: FundingView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
