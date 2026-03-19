import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import ProfileView from './ProfileView.vue'
import * as userApi from '../api/user'

vi.mock('vant', () => ({
  showToast: vi.fn(),
  showDialog: vi.fn(),
  showImagePreview: vi.fn(),
}))

vi.mock('../api/user', () => ({
  getMe: vi.fn(),
  getAccountFuture: vi.fn(),
  getAccountStock: vi.fn(),
  getComplianceFuture: vi.fn(),
  getComplianceStock: vi.fn(),
  postComplianceReport: vi.fn(),
  postComplianceStockReport: vi.fn(),
  postComplianceAgreement: vi.fn(),
  postComplianceStockAgreement: vi.fn(),
  postComplianceTestRecord: vi.fn(),
  postComplianceStockTestRecord: vi.fn(),
  postComplianceConfirmation: vi.fn(),
  postComplianceStockConfirmation: vi.fn(),
}))

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/profile', component: ProfileView },
    { path: '/account-binding', component: { template: '<div>Account Binding</div>' } },
  ],
})

describe('ProfileView', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/profile')
  })

  it('shows user information', async () => {
    vi.mocked(userApi.getMe).mockResolvedValue({
      data: { code: 0, data: { username: 'testuser', avatar: null } },
    } as any)
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getAccountStock).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getComplianceFuture).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)
    vi.mocked(userApi.getComplianceStock).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)

    const wrapper = mount(ProfileView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('testuser')
  })

  it('shows account binding status', async () => {
    vi.mocked(userApi.getMe).mockResolvedValue({
      data: { code: 0, data: { username: 'testuser', avatar: null } },
    } as any)
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: { account_id: '123456' } },
    } as any)
    vi.mocked(userApi.getAccountStock).mockResolvedValue({
      data: { code: 0, data: { account_id: '654321' } },
    } as any)
    vi.mocked(userApi.getComplianceFuture).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)
    vi.mocked(userApi.getComplianceStock).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)

    const wrapper = mount(ProfileView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('期货 · 中银期货')
    expect(wrapper.text()).toContain('股票 · 国金证券')
  })

  it('shows compliance status', async () => {
    vi.mocked(userApi.getMe).mockResolvedValue({
      data: { code: 0, data: { username: 'testuser', avatar: null } },
    } as any)
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getAccountStock).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getComplianceFuture).mockResolvedValue({
      data: { code: 0, data: { status: 'confirmed' } },
    } as any)
    vi.mocked(userApi.getComplianceStock).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)

    const wrapper = mount(ProfileView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('合规状态')
  })

  it('shows stock compliance tab', async () => {
    vi.mocked(userApi.getMe).mockResolvedValue({
      data: { code: 0, data: { username: 'testuser', avatar: null } },
    } as any)
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getAccountStock).mockResolvedValue({
      data: { code: 0, data: null },
    } as any)
    vi.mocked(userApi.getComplianceFuture).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)
    vi.mocked(userApi.getComplianceStock).mockResolvedValue({
      data: { code: 0, data: {} },
    } as any)

    const wrapper = mount(ProfileView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    // 切换到股票合规标签
    const stockComplianceTab = wrapper.find('.compliance-menu')
    expect(stockComplianceTab.exists()).toBe(true)
  })
})
