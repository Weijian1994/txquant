import { describe, it, expect, beforeEach } from 'vitest'
import { createRouter, createMemoryHistory } from 'vue-router'

const Home = { template: '<div>Home</div>' }
const Login = { template: '<div>Login</div>' }

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/login', component: Login, meta: { requiresAuth: false } },
    { path: '/home', component: Home, meta: { requiresAuth: true } },
    { path: '/', redirect: '/home' },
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

describe('router beforeEach', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('redirects to /login when no token and visiting protected route', async () => {
    await router.push('/home')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('allows access to /home when token exists', async () => {
    localStorage.setItem('token', 'jwt')
    await router.push('/home')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/home')
  })

  it('redirects to /home when token exists and visiting /login', async () => {
    localStorage.setItem('token', 'jwt')
    await router.push('/login')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/home')
  })

  it('allows access to /login when no token', async () => {
    await router.push('/login')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/login')
  })
})
