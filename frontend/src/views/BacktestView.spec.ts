import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import BacktestView from './BacktestView.vue'
import { useStrategyStore } from '../stores/strategy'
import * as userApi from '../api/user'

vi.mock('vant', () => ({
  showToast: vi.fn(),
  Popup: { name: 'van-popup' },
}))

vi.mock('../api/user', () => ({
  postBacktest: vi.fn(),
  getBacktestResult: vi.fn(),
  downloadBacktestCsv: vi.fn(),
}))

// 简化模拟，避免语法错误
vi.mock('../api/strategy', () => ({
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
    { path: '/backtest', component: BacktestView },
    { path: '/profile', component: { template: '<div>Profile</div>' } },
  ],
})

describe('BacktestView', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/backtest')
  })

  it('shows backtest form', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
        { code: 'cu2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('新建回测')
    expect(wrapper.text()).toContain('选择品种')
    expect(wrapper.text()).toContain('开始日期')
    expect(wrapper.text()).toContain('结束日期')
    expect(wrapper.text()).toContain('初始资金')
  })

  it('syncs symbols from strategy config', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('span[data-tooltip="从品种配置同步"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('已从品种配置同步 1 个品种')
  })

  it('validates dates', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('input[type="date"]:first-child').setValue('2025-12-31')
    await wrapper.find('input[type="date"]:last-child').setValue('2025-01-01')
    await wrapper.find('.header-icon:last-child').trigger('click')

    const { showToast } = await import('vant')
    expect(showToast).toHaveBeenCalledWith('开始日期不能晚于结束日期')
  })

  it('submits backtest task', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    vi.mocked(userApi.postBacktest).mockResolvedValue({
      data: { code: 0, data: { task_id: 1 } },
    } as any)

    vi.mocked(userApi.getBacktestResult).mockResolvedValue({
      data: { code: 0, data: { status: 'completed', stats: { total_trades: 10, win_rate: 0.6, initial_capital: 100000, final_capital: 110000, total_pnl: 10000, max_drawdown: 0.05, avg_win: 500, avg_loss: 300, profit_factor: 1.5 } } },
    } as any)

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('input[type="date"]:first-child').setValue('2025-01-01')
    await wrapper.find('input[type="date"]:last-child').setValue('2025-12-31')
    await wrapper.find('input[type="number"]').setValue('100000')
    await wrapper.find('.header-icon:last-child').trigger('click')
    await wrapper.find('.modal-btn.confirm').trigger('click')
    await flushPromises()

    expect(userApi.postBacktest).toHaveBeenCalled()
  })

  it('shows backtest results', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    vi.mocked(userApi.postBacktest).mockResolvedValue({
      data: { code: 0, data: { task_id: 1 } },
    } as any)

    vi.mocked(userApi.getBacktestResult).mockResolvedValue({
      data: { code: 0, data: { status: 'completed', stats: { total_trades: 10, win_rate: 0.6, initial_capital: 100000, final_capital: 110000, total_pnl: 10000, max_drawdown: 0.05, avg_win: 500, avg_loss: 300, profit_factor: 1.5 } } },
    } as any)

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('input[type="date"]:first-child').setValue('2025-01-01')
    await wrapper.find('input[type="date"]:last-child').setValue('2025-12-31')
    await wrapper.find('input[type="number"]').setValue('100000')
    await wrapper.find('.header-icon:last-child').trigger('click')
    await wrapper.find('.modal-btn.confirm').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('回测结果')
    expect(wrapper.text()).toContain('总交易次数: 10')
    expect(wrapper.text()).toContain('胜率: 60.0%')
    expect(wrapper.text()).toContain('初始资金: ¥100,000')
    expect(wrapper.text()).toContain('最终资金: ¥110,000')
  })

  it('downloads backtest report', async () => {
    const strategyStore = useStrategyStore()
    strategyStore.config = {
      symbols: [
        { code: 'rb2505', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true },
      ],
      risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
    }

    vi.mocked(userApi.postBacktest).mockResolvedValue({
      data: { code: 0, data: { task_id: 1 } },
    } as any)

    vi.mocked(userApi.getBacktestResult).mockResolvedValue({
      data: { code: 0, data: { status: 'completed', stats: { total_trades: 10, win_rate: 0.6, initial_capital: 100000, final_capital: 110000, total_pnl: 10000, max_drawdown: 0.05, avg_win: 500, avg_loss: 300, profit_factor: 1.5 }, download_url: '/api/backtest/1/download' } },
    } as any)

    vi.mocked(userApi.downloadBacktestCsv).mockResolvedValue()

    const wrapper = mount(BacktestView, {
      global: { plugins: [createPinia(), router] },
    })
    await flushPromises()

    await wrapper.find('input[type="date"]:first-child').setValue('2025-01-01')
    await wrapper.find('input[type="date"]:last-child').setValue('2025-12-31')
    await wrapper.find('input[type="number"]').setValue('100000')
    await wrapper.find('.header-icon:last-child').trigger('click')
    await wrapper.find('.modal-btn.confirm').trigger('click')
    await flushPromises()

    await wrapper.find('a[href="#"]').trigger('click')
    await flushPromises()

    expect(userApi.downloadBacktestCsv).toHaveBeenCalledWith(1)
  })
})
