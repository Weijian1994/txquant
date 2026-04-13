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
  Popup: {},
}))

// 简化模拟，避免语法错误
vi.mock('../api/strategy', () => ({
  putStrategies: vi.fn(),
  getStrategies: vi.fn(),
}))

vi.mock('../api/user', () => ({
  getAccountFuture: vi.fn(() => Promise.resolve({ data: { code: 0, data: { account_id: '' } } })),
}))

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/config', component: ConfigView },
    { path: '/home', component: { template: '<div>Home</div>' } },
  ],
})

describe('ConfigView', () => {
  let pinia: ReturnType<typeof createPinia>
  beforeEach(async () => {
    pinia = createPinia()
    setActivePinia(pinia)
    vi.clearAllMocks()
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: { code: 0, data: { symbols: [], risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 }, status: 'paused' } },
    } as any)
    await router.push('/config')
  })

  it('shows empty state when no symbols configured', async () => {
    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('暂无品种配置')
    expect(wrapper.text()).toContain('点击下方按钮添加交易品种')
  })

  it('shows symbol configuration with carousel', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [
            { code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' },
            { code: 'cu2505', market: 'future', liquidity: 1.5, trend: 1.2, volatility: 1.8, enabled: false, mode: 'sim' },
          ],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('品种配置')
    expect(wrapper.text()).toContain('rb2605')
    expect(wrapper.text()).toContain('cu2505')
    expect(wrapper.find('.carousel-container').exists()).toBe(true)
  })

  it('shows risk configuration', async () => {
    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('风控设置')
    expect(wrapper.text()).toContain('期货最大持仓')
    expect(wrapper.text()).toContain('每日亏损限额')
  })

  it('allows adding new symbol with validation', async () => {
    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    // 打开添加弹窗
    await wrapper.find('.btn-secondary').trigger('click')
    await flushPromises()

    // 输入品种信息
    await wrapper.find('select.modal-input').setValue('future')
    await wrapper.find('input[placeholder="例如 rb2605"]').setValue('rb2605')

    // 确认添加
    const btns = wrapper.findAll('.modal-btn.confirm')
    await btns[btns.length - 1].trigger('click')
    await flushPromises()

    const strategyStore = useStrategyStore()
    expect(strategyStore.config.symbols).toHaveLength(1)
    expect(strategyStore.config.symbols[0].code).toBe('rb2605')
  })

  it('validates symbol code format', async () => {
    const { showToast } = await import('vant')
    vi.mocked(showToast).mockImplementation(() => {})

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    // 打开添加弹窗
    await wrapper.find('.btn-secondary').trigger('click')
    await flushPromises()

    // 输入无效的期货代码
    await wrapper.find('select.modal-input').setValue('future')
    await wrapper.find('input[placeholder="例如 rb2605"]').setValue('invalid')
    const btns = wrapper.findAll('.modal-btn.confirm')
    await btns[btns.length - 1].trigger('click')
    await flushPromises()

    expect(showToast).toHaveBeenCalledWith('期货代码格式不正确，请输入字母+数字，如rb2605')
  })

  it('allows removing symbol with confirmation', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [{ code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' }],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    const { showConfirmDialog } = await import('vant')
    vi.mocked(showConfirmDialog).mockResolvedValue(true)

    await wrapper.find('.delete-icon').trigger('click')
    await flushPromises()

    const strategyStore = useStrategyStore()
    expect(strategyStore.config.symbols).toHaveLength(0)
  })

  it('allows updating symbol parameters', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [{ code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' }],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    const rows = wrapper.findAll('.param-row')
    await rows[0].findAll('.param-btn')[1].trigger('mousedown')
    await rows[0].findAll('.param-btn')[1].trigger('mouseup')
    await flushPromises()

    const strategyStore = useStrategyStore()
    expect(strategyStore.config.symbols[0].liquidity).toBe(1.1)
  })

  it('allows toggling symbol enabled status', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [{ code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' }],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    // 切换启用状态
    await wrapper.find('.custom-switch').trigger('click')
    await flushPromises()

    const strategyStore = useStrategyStore()
    expect(strategyStore.config.symbols[0].enabled).toBe(false)
  })

  it('saves configuration with password confirmation', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [{ code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' }],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    vi.mocked(strategyApi.putStrategies).mockResolvedValue({
      data: { code: 0, msg: 'success' },
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    // 点击保存按钮
    await wrapper.find('.header-icon:last-child').trigger('click')
    await flushPromises()

    // 确认密码对话框应该显示
    expect(wrapper.findComponent({ name: 'PasswordConfirmDialog' }).exists()).toBe(true)
  })

  it('handles page navigation in carousel', async () => {
    vi.mocked(strategyApi.getStrategies).mockResolvedValue({
      data: {
        code: 0,
        data: {
          symbols: [
            { code: 'rb2605', market: 'future', liquidity: 1.0, trend: 1.0, volatility: 1.0, enabled: true, mode: 'sim' },
            { code: 'cu2505', market: 'future', liquidity: 1.5, trend: 1.2, volatility: 1.8, enabled: false, mode: 'sim' },
          ],
          risk: { max_position_stock: 10, max_position_future: 10, daily_loss_limit: 5000 },
          status: 'paused'
        }
      }
    } as any)

    const wrapper = mount(ConfigView, {
      global: { plugins: [pinia, router], provide: { modal: { show: vi.fn(), hide: vi.fn() } } },
    })
    await flushPromises()

    // 点击下一页
    await wrapper.find('.carousel-btn.next').trigger('click')
    await flushPromises()

    // 应该能看到第二页的内容
    expect(wrapper.text()).toContain('cu2505')
  })
})
