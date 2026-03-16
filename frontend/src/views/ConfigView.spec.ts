import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import ConfigView from './ConfigView.vue'
import { useStrategyStore } from '../stores/strategy'
import * as strategyApi from '../api/strategy'

vi.mock('vant', () => ({
  showToast: vi.fn(),
  showConfirmDialog: vi.fn(),
  Switch: { name: 'van-switch' },
  Popup: { name: 'van-popup' },
}))

// 简化模拟，避免语法错误
vi.mock('../api/strategy', () => ({
  putStrategies: vi.fn(),
  getStrategies: vi.fn(() => Promise.resolve({
    data: {
      code: 0,
      data: {
        symbols: [],
        risk: {
          max_position_per_symbol: 10,
          daily_loss_limit: 5000
        },
        status: 'paused'
      }
    }
  }))
}))

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/config', component: ConfigView },
    { path: '/home', component: { template: '<div>Home</div>' } },
  ],
})

describe('ConfigView', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/config')
  })

  it('shows symbol configuration', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(ConfigView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('品种配置')
    expect(wrapper.text()).toContain('rb2505')
  })

  it('shows risk configuration', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(ConfigView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('风控设置')
    expect(wrapper.text()).toContain('单品种最大持仓')
    expect(wrapper.text()).toContain('每日亏损限额')
  })

  it('allows adding new symbol', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(ConfigView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('.btn-secondary').trigger('click')
    await wrapper.find('input[placeholder="例如 rb2505"]').setValue('cu2505')
    await wrapper.find('.modal-btn.confirm').trigger('click')

    expect(strategyStore.config.symbols).toHaveLength(1)
    expect(strategyStore.config.symbols[0].code).toBe('cu2505')
  })

  it('allows removing symbol', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(ConfigView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    const { showConfirmDialog } = await import('vant')
    vi.mocked(showConfirmDialog).mockResolvedValue(true)

    await wrapper.find('.delete-icon').trigger('click')
    await flushPromises()

    expect(strategyStore.config.symbols).toHaveLength(0)
  })

  it('saves configuration', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    vi.mocked(strategyApi.putStrategies).mockResolvedValue({
      data: { code: 0, msg: 'success' },
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('.header-icon:last-child').trigger('click')
    await wrapper.find('.modal-btn.confirm').trigger('click')
    await flushPromises()

    expect(strategyApi.putStrategies).toHaveBeenCalled()
  })
})
