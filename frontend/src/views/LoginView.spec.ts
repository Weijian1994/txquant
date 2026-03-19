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
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/login')
  })

  it('shows username and password fields', () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [createPinia(), router] },
    })
    expect(wrapper.find('input[type="text"]').exists()).toBe(true)
    expect(wrapper.find('input[type="password"]').exists()).toBe(true)
  })

  it('button disabled when username too short', async () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [createPinia(), router] },
    })
    await wrapper.find('input[type="text"]').setValue('ab')
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button.btn-primary').attributes('disabled')).toBeDefined()
  })

  it('button disabled when password too short', async () => {
    const wrapper = mount(LoginView, {
      global: { plugins: [createPinia(), router] },
    })
    await wrapper.find('input[type="password"]').setValue('12345')
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button.btn-primary').attributes('disabled')).toBeDefined()
  })

  it('click login calls api and navigates on success', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { code: 0, msg: 'success', data: { token: 'jwt' } },
    } as any)
    const wrapper = mount(LoginView, {
      global: { plugins: [createPinia(), router] },
    })
    await wrapper.find('input[type="text"]').setValue('admin')
    await wrapper.find('input[type="password"]').setValue('Aimbobox00!?')
    await wrapper.vm.$nextTick()
    await wrapper.find('button.btn-primary').trigger('click')
    await flushPromises()
    expect(authApi.login).toHaveBeenCalledWith({ username: 'admin', password: 'Aimbobox00!?' })
    expect(router.currentRoute.value.path).toBe('/home')
  })
})
