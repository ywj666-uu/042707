import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '@/stores/user'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/login/index.vue'),
    meta: { title: '登录', requiresAuth: false }
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/dashboard/index.vue'),
        meta: { title: '仪表盘', icon: 'Odometer' }
      },
      {
        path: 'tenants',
        name: 'Tenants',
        component: () => import('@/views/tenants/index.vue'),
        meta: { title: '租户管理', icon: 'OfficeBuilding', roles: ['superuser'] }
      },
      {
        path: 'sites',
        name: 'Sites',
        component: () => import('@/views/sites/index.vue'),
        meta: { title: '站点管理', icon: 'Location' }
      },
      {
        path: 'spaces',
        name: 'Spaces',
        component: () => import('@/views/spaces/index.vue'),
        meta: { title: '空间管理', icon: 'Grid' },
        children: [
          {
            path: '',
            name: 'SpaceList',
            component: () => import('@/views/spaces/list.vue'),
            meta: { title: '空间列表' }
          },
          {
            path: 'types',
            name: 'SpaceTypes',
            component: () => import('@/views/spaces/types.vue'),
            meta: { title: '空间类型' }
          },
          {
            path: 'maintenances',
            name: 'SpaceMaintenances',
            component: () => import('@/views/spaces/maintenances.vue'),
            meta: { title: '维护管理' }
          }
        ]
      },
      {
        path: 'bookings',
        name: 'Bookings',
        component: () => import('@/views/bookings/index.vue'),
        meta: { title: '预订管理', icon: 'Calendar' },
        children: [
          {
            path: '',
            name: 'BookingList',
            component: () => import('@/views/bookings/list.vue'),
            meta: { title: '预订列表' }
          },
          {
            path: 'calendar',
            name: 'BookingCalendar',
            component: () => import('@/views/bookings/calendar.vue'),
            meta: { title: '日历视图' }
          },
          {
            path: 'create',
            name: 'CreateBooking',
            component: () => import('@/views/bookings/create.vue'),
            meta: { title: '创建预订' }
          }
        ]
      },
      {
        path: 'customers',
        name: 'Customers',
        component: () => import('@/views/customers/index.vue'),
        meta: { title: '客户管理', icon: 'User' },
        children: [
          {
            path: '',
            name: 'CustomerList',
            component: () => import('@/views/customers/list.vue'),
            meta: { title: '客户列表' }
          },
          {
            path: 'profiles',
            name: 'CustomerProfiles',
            component: () => import('@/views/customers/profiles.vue'),
            meta: { title: '客户画像' }
          },
          {
            path: 'predictions',
            name: 'CustomerPredictions',
            component: () => import('@/views/customers/predictions.vue'),
            meta: { title: '续约预测' }
          }
        ]
      },
      {
        path: 'billing',
        name: 'Billing',
        component: () => import('@/views/billing/index.vue'),
        meta: { title: '计费管理', icon: 'Money' },
        children: [
          {
            path: '',
            name: 'BillingList',
            component: () => import('@/views/billing/list.vue'),
            meta: { title: '账单列表' }
          },
          {
            path: 'invoices',
            name: 'Invoices',
            component: () => import('@/views/billing/invoices.vue'),
            meta: { title: '发票管理' }
          },
          {
            path: 'utilities',
            name: 'Utilities',
            component: () => import('@/views/billing/utilities.vue'),
            meta: { title: '水电分摊' }
          }
        ]
      },
      {
        path: 'recommendations',
        name: 'Recommendations',
        component: () => import('@/views/recommendations/index.vue'),
        meta: { title: '智能推荐', icon: 'MagicStick' }
      },
      {
        path: 'reports',
        name: 'Reports',
        component: () => import('@/views/reports/index.vue'),
        meta: { title: '报表分析', icon: 'DataAnalysis' }
      },
      {
        path: 'system',
        name: 'System',
        component: () => import('@/views/system/index.vue'),
        meta: { title: '系统设置', icon: 'Setting' },
        children: [
          {
            path: 'users',
            name: 'SystemUsers',
            component: () => import('@/views/system/users.vue'),
            meta: { title: '用户管理' }
          },
          {
            path: 'roles',
            name: 'SystemRoles',
            component: () => import('@/views/system/roles.vue'),
            meta: { title: '角色管理' }
          },
          {
            path: 'permissions',
            name: 'SystemPermissions',
            component: () => import('@/views/system/permissions.vue'),
            meta: { title: '权限管理' }
          }
        ]
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

router.beforeEach(async (to, from, next) => {
  document.title = to.meta.title ? `${to.meta.title} - 联合办公空间智慧运营平台` : '联合办公空间智慧运营平台'

  const userStore = useUserStore()
  const requiresAuth = to.meta.requiresAuth !== false

  if (requiresAuth && !userStore.isAuthenticated) {
    next({ name: 'Login', query: { redirect: to.fullPath } })
    return
  }

  if (to.meta.roles && to.meta.roles.length > 0) {
    const hasPermission = to.meta.roles.some(role => userStore.roles.includes(role))
    if (!hasPermission && !userStore.isSuperUser) {
      next({ name: 'Dashboard' })
      return
    }
  }

  next()
})

export default router
