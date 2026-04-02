import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'Login', component: () => import('../views/LoginView.vue'), meta: { requiresAuth: false } },
    { path: '/', redirect: '/home' },
    { path: '/home', name: 'Home', component: () => import('../views/HomeView.vue'), meta: { requiresAuth: true } },
    { path: '/config', name: 'Config', component: () => import('../views/ConfigView.vue'), meta: { requiresAuth: true } },
    { path: '/profile', name: 'Profile', component: () => import('../views/ProfileView.vue'), meta: { requiresAuth: true } },
    { path: '/account-binding', name: 'AccountBinding', component: () => import('../views/AccountBindingView.vue'), meta: { requiresAuth: true } },
    { path: '/backtest', name: 'Backtest', component: () => import('../views/BacktestView.vue'), meta: { requiresAuth: true } },
    { path: '/trading-record', name: 'TradingRecord', component: () => import('../views/TradingRecordView.vue'), meta: { requiresAuth: true } },
  ],
})

router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('token')
  if (to.meta.requiresAuth === true && !token) {
    next({ path: '/login' })
    return
  }
  if (to.path === '/login' && token) {
    next({ path: '/home' })
    return
  }
  next()
})

export default router
