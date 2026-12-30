import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: () => {
      const auth = useAuthStore()
      if (!auth.isAuthenticated) return '/login'
      return auth.isAdmin ? '/admin/intelligence' : '/guardian'
    },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { guestOnly: true, title: '登录 · 银龄守护盾' },
  },
  {
    path: '/admin/login',
    name: 'admin-login',
    component: () => import('@/views/admin/AdminLoginView.vue'),
    meta: { adminLoginOnly: true, title: '平台管理员登录 · 银龄守护盾' },
  },
  {
    path: '/guardian',
    component: () => import('@/layouts/GuardianLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'guardian-dashboard',
        component: () => import('@/views/guardian/GuardianDashboardView.vue'),
        meta: { title: '我的亲情守护台 · 银龄守护盾' },
      },
    ],
  },
  {
    path: '/admin',
    component: () => import('@/layouts/AdminLayout.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
    redirect: '/admin/intelligence',
    children: [
      {
        path: 'intelligence',
        name: 'admin-intelligence',
        component: () => import('@/views/admin/AdminOverviewView.vue'),
        meta: { title: '社区反诈情报总览 · 银龄守护盾' },
      },
      {
        path: 'threats',
        name: 'admin-threats',
        component: () => import('@/views/admin/AdminThreatsView.vue'),
        meta: { title: '社区威胁情报库 · 银龄守护盾' },
      },
      {
        path: 'ml-lab',
        name: 'admin-ml-lab',
        component: () => import('@/views/admin/AdminMlLabView.vue'),
        meta: { title: '专属特征库与模型实验室 · 银龄守护盾' },
      },
      {
        path: 'llm-pool',
        name: 'admin-llm-pool',
        component: () => import('@/views/admin/AdminLlmPoolView.vue'),
        meta: { title: '多平台 LLM 故障转移池 · 银龄守护盾' },
      },
      {
        path: 'configs',
        name: 'admin-configs',
        component: () => import('@/views/admin/AdminConfigsView.vue'),
        meta: { title: '系统动态策略与社区管理 · 银龄守护盾' },
      },
      {
        path: 'audit-logs',
        name: 'admin-audit-logs',
        component: () => import('@/views/admin/AdminAuditLogsView.vue'),
        meta: { title: '全平台设备与操作审计 · 银龄守护盾' },
      },
    ],
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/ForbiddenView.vue'),
    meta: { requiresAuth: true, title: '访问受限 · 银龄守护盾' },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const realtime = useRealtimeStore()

  if (!auth.initialized) {
    await auth.bootstrap()
  }

  if (to.meta.adminLoginOnly) {
    if (auth.isAuthenticated && auth.isAdmin) {
      realtime.connect()
      return '/admin/intelligence'
    }
    return true
  }

  if (to.meta.guestOnly && auth.isAuthenticated) {
    realtime.connect()
    return auth.isAdmin ? '/admin/intelligence' : '/guardian'
  }

  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    realtime.disconnect()
    const loginPath = to.meta.requiresAdmin ? '/admin/login' : '/login'
    return { path: loginPath, query: { redirect: to.fullPath } }
  }

  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return '/403'
  }

  if (auth.isAuthenticated) {
    realtime.connect()
  }

  return true
})

router.afterEach((to) => {
  const title = to.meta?.title as string | undefined
  if (title) {
    document.title = title
  }
})

export default router
