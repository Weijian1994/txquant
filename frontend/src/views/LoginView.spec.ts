import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import LoginView from './LoginView.vue'
import * as authApi from '../api/auth'

vi.mock('vant', () => ({
  showToast: vi.fn(),
}))

vi.mock('../api/auth', () => ({
  login: vi.fn(),
}))

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/login', component: LoginView },
    { path: '/home', component: { template: '<div>Home</div>' } },
  ],
})

describe('LoginView', () => {
  let pinia: ReturnType<typeof createPinia>
  beforeEach(async () => {
    pinia = createPinia()
    setActivePinia(pinia)
    vi.clearAllMocks()
    await router.push('/login')
  })

  it('shows username and password fields', () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [pinia, router] },
    })
    expect(wrapper.find('input[placeholder="请输入用户名"]').exists()).toBe(true)
    expect(wrapper.find('input[placeholder="请输入密码"]').exists()).toBe(true)
  })

  it('button disabled when username too short', async () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [pinia, router] },
    })
    await wrapper.find('input[placeholder="请输入用户名"]').setValue('ab')
    await wrapper.find('input[placeholder="请输入密码"]').setValue('Abc1!2')
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button.login-button').attributes('disabled')).toBeDefined()
  })

  it('button disabled when password too short', async () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [pinia, router] },
    })
    await wrapper.find('input[placeholder="请输入用户名"]').setValue('admin')
    await wrapper.find('input[placeholder="请输入密码"]').setValue('12345')
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button.login-button').attributes('disabled')).toBeDefined()
  })

  it('click login calls api and navigates on success', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { code: 0, msg: 'success', data: { token: 'jwt' } },
    } as any)
    const wrapper = mount(LoginView, {
      global: { plugins: [pinia, router] },
    })
    await wrapper.find('input[placeholder="请输入用户名"]').setValue('admin')
    await wrapper.find('input[placeholder="请输入密码"]').setValue('Admin123456!')
    await wrapper.vm.$nextTick()
    await wrapper.find('form.login-form').trigger('submit')
    await flushPromises()
    expect(authApi.login).toHaveBeenCalledWith({ username: 'admin', password: 'Admin123456!' })
    expect(router.currentRoute.value.path).toBe('/home')
  })
})
