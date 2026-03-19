import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import HomeView from './HomeView.vue'
import * as userApi from '../api/user'
import * as strategyApi from '../api/strategy'

vi.mock('vant', () => ({
  showToast: vi.fn(),
}))

vi.mock('../api/user', () => ({
  getAccountFuture: vi.fn(),
  getAccountSummary: vi.fn(),
  getPositions: vi.fn(),
  closePositions: vi.fn(),
}))

vi.mock('../api/strategy', () => ({
  getStrategies: vi.fn(),
  startAllStrategies: vi.fn(),
  pauseAllStrategies: vi.fn(),
}))

vi.mock('../composables/useWebSocket', () => ({
  useWebSocket: vi.fn(() => ({
    status: 'connected',
    connected: true,
    connect: vi.fn(),
    disconnect: vi.fn(),
  })),
  buildWsUrl: vi.fn(() => 'ws://localhost:8000/ws'),
}))

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/home', component: HomeView },
    { path: '/config', component: { template: '<div>Config</div>' } },
  ],
})

describe('HomeView', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/home')
  })

  it('shows asset information', async () => {
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: { mode: 'sim' } },
    } as any)
    vi.mocked(userApi.getAccountSummary).mockResolvedValue({
      data: { code: 0, data: { total_asset: 100000, today_pnl: 500 } },
    } as any)
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: { code: 0, data: { status: 'paused' } },
    } as any)
    vi.mocked(userApi.getPositions).mockResolvedValue({
      data: { code: 0, data: [] },
    } as any)

    const wrapper = mount(HomeView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('总资产')
    expect(wrapper.text()).toContain('今日盈亏')
  })

  it('shows strategy control', async () => {
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: { mode: 'sim' } },
    } as any)
    vi.mocked(userApi.getAccountSummary).mockResolvedValue({
      data: { code: 0, data: { total_asset: 100000, today_pnl: 500 } },
    } as any)
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: { code: 0, data: { status: 'paused' } },
    } as any)
    vi.mocked(userApi.getPositions).mockResolvedValue({
      data: { code: 0, data: [] },
    } as any)

    const wrapper = mount(HomeView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('策略总开关')
  })

  it('shows position list', async () => {
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: { mode: 'sim' } },
    } as any)
    vi.mocked(userApi.getAccountSummary).mockResolvedValue({
      data: { code: 0, data: { total_asset: 100000, today_pnl: 500 } },
    } as any)
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: { code: 0, data: { status: 'paused' } },
    } as any)
    vi.mocked(userApi.getPositions).mockResolvedValue({
      data: { code: 0, data: [
        { symbol: 'rb2605', direction: 'long', volume: 2, unrealized_pnl: 100, mode: 'sim' }
      ] },
    } as any)

    const wrapper = mount(HomeView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('当前持仓')
    expect(wrapper.text()).toContain('rb2605')
  })

  it('shows empty position message when no positions', async () => {
    vi.mocked(userApi.getAccountFuture).mockResolvedValue({
      data: { code: 0, data: { mode: 'sim' } },
    } as any)
    vi.mocked(userApi.getAccountSummary).mockResolvedValue({
      data: { code: 0, data: { total_asset: 100000, today_pnl: 500 } },
    } as any)
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: { code: 0, data: { status: 'paused' } },
    } as any)
    vi.mocked(userApi.getPositions).mockResolvedValue({
      data: { code: 0, data: [] },
    } as any)

    const wrapper = mount(HomeView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('暂无持仓')
  })
})
