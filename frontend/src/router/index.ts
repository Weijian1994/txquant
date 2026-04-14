import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'
import type { RouteMeta } from '../types'

// 路由配置
const routes: RouteRecordRaw[] = [
  { 
    path: '/login', 
    name: 'Login', 
    component: () => import('../views/LoginView.vue'), 
    meta: { 
      requiresAuth: false,
      title: '登录',
      noBottomPadding: true
    } 
  },
  { 
    path: '/welcome', 
    name: 'Welcome', 
    component: () => import('../views/WelcomeView.vue'), 
    meta: { 
      requiresAuth: false,
      title: '欢迎',
      noBottomPadding: true
    } 
  },
  { path: '/', redirect: '/welcome' },
  { 
    path: '/home', 
    name: 'Home', 
    component: () => import('../views/HomeView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '首页'
    } 
  },
  { 
    path: '/config', 
    name: 'Config', 
    component: () => import('../views/ConfigView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '策略配置'
    } 
  },
  { 
    path: '/profile', 
    name: 'Profile', 
    component: () => import('../views/ProfileView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '个人中心'
    } 
  },
  { 
    path: '/account-binding', 
    name: 'AccountBinding', 
    component: () => import('../views/AccountBindingView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '账户绑定',
      noBottomPadding: true
    } 
  },
  { 
    path: '/backtest', 
    name: 'Backtest', 
    component: () => import('../views/BacktestView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '回测',
      noBottomPadding: true
    } 
  },
  { 
    path: '/trading-record', 
    name: 'TradingRecord', 
    component: () => import('../views/TQTradingRecordView.vue'), 
    meta: { 
      requiresAuth: true,
      title: '交易记录'
    } 
  },
  // 404页面
  { 
    path: '/:pathMatch(.*)*', 
    redirect: '/home' 
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, savedPosition) {
    // 保持滚动位置
    if (savedPosition) {
      return savedPosition
    } else {
      return { top: 0 }
    }
  }
})

// 路由守卫
router.beforeEach((to, from, next) => {
  // 设置页面标题
  const title = (to.meta as RouteMeta).title
  if (title) {
    document.title = `${title} - 量化交易系统`
  }
  
  // 检查认证状态
  const token = localStorage.getItem('token')
  const isAuthenticated = !!token
  
  // 开发环境下，跳过登录验证
  if (import.meta.env.DEV) {
    next()
    return
  }
  
  // 未认证用户访问需要认证的页面，重定向到登录页
  if ((to.meta as RouteMeta).requiresAuth === true && !isAuthenticated) {
    next({ path: '/login' })
    return
  }
  
  // 已认证用户访问登录页或欢迎页，重定向到首页
  if ((to.path === '/login' || to.path === '/welcome') && isAuthenticated) {
    next({ path: '/home' })
    return
  }
  
  // 继续导航
  next()
})

// 路由后置守卫，用于页面访问统计等
router.afterEach((to, from) => {
  // 可以在这里添加页面访问统计、日志记录等
  console.log(`导航到: ${to.path}`)
})

export default router
