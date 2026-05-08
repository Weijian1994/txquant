<script setup lang="ts">
import { ref, onMounted, inject, watch, computed, onUnmounted, h } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, showConfirmDialog } from 'vant'
import { useStrategyStore } from '../stores/strategy'
import type { SymbolConfig } from '../api/strategy'
import { putStrategies } from '../api/strategy'
import { getAccountFuture } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'
import LoadingComponent from '../components/LoadingComponent.vue'
import { useKeyboard } from '../composables/useKeyboard'

const router = useRouter()
const strategyStore = useStrategyStore()
const modal = inject('modal')
const { isKeyboardActive, keyboardHeight, isLandscape } = useKeyboard()

const showPassword = ref(false)
const showAddModal = ref(false)
const hasRealAccount = ref(false) // 实盘账户绑定状态
const newSymbol = ref<Partial<SymbolConfig>>({
  code: '',
  market: 'future',
  liquidity: 1.0,
  trend: 1.0,
  volatility: 1.0,
  enabled: true,
  mode: 'sim', // 默认模拟盘
  risk: {
    max_position: 10,
    stop_loss: 2,
    take_profit: 5
  }
})

const activeInput = ref(null)

// 计算弹出框的样式 - 根据键盘高度动态调整
const popupStyle = computed(() => {
  if (isKeyboardActive.value) {
    return {
      transform: `translateY(-${keyboardHeight.value}px)`
    }
  }
  return {
    transform: 'translateY(0)'
  }
})

// 计算对话框的样式
const dialogStyle = computed(() => {
  const style: Record<string, string> = {}
  
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整对话框的最大高度
    // iPhone13横屏模式下键盘占用更多空间，需要更小的maxHeight
    style.maxHeight = isLandscape.value ? '50vh' : '70vh'
    style.paddingBottom = isLandscape.value ? '16px' : '24px'
  } else {
    style.maxHeight = isLandscape.value ? '75vh' : '85vh'
  }
  
  return style
})

// 缓存策略配置，避免重复计算
const symbols = computed(() => strategyStore.config.symbols)
const riskConfig = computed(() => strategyStore.config.risk)

// 分页相关
const currentPage = ref(1)
const itemsPerPage = ref(1)

// 分页处理
const paginatedSymbols = computed(() => {
  const pages = []
  for (let i = 0; i < symbols.value.length; i += itemsPerPage.value) {
    pages.push(symbols.value.slice(i, i + itemsPerPage.value))
  }
  return pages
})

const totalPages = computed(() => paginatedSymbols.value.length)

// 页面切换
function prevPage() {
  if (currentPage.value > 1) {
    currentPage.value--
  }
}

function nextPage() {
  if (currentPage.value < totalPages.value) {
    currentPage.value++
  }
}

function goToPage(page: number) {
  currentPage.value = page
}

const isLoading = ref(true)
const errorMsg = ref('')

async function initData() {
  isLoading.value = true
  errorMsg.value = ''
  
  try {
    // 获取策略配置
    await strategyStore.fetchConfig()
    
    // 获取实盘账户信息，检查是否绑定了实盘账户
    const response = await getAccountFuture()
    if (response.data.code === 0 && response.data.data) {
      hasRealAccount.value = response.data.data.account_id !== ''
    }
  } catch (error) {
    console.error('初始化数据失败:', error)
    errorMsg.value = '初始化数据失败，请刷新页面重试'
  } finally {
    isLoading.value = false
  }
}

onMounted(async () => {
  await initData()
  
  // 监听输入框焦点
  document.addEventListener('focusin', handleFocusIn)
  document.addEventListener('focusout', handleFocusOut)
})

// 清理定时器
onUnmounted(() => {
  stopParamRepeat()
  document.removeEventListener('focusin', handleFocusIn)
  document.removeEventListener('focusout', handleFocusOut)
})

function handleFocusIn(event) {
  if (event.target.tagName === 'INPUT' || event.target.tagName === 'SELECT') {
    activeInput.value = event.target
    // 滚动到可见区域
    setTimeout(() => {
      if (activeInput.value && typeof activeInput.value.scrollIntoView === 'function') {
        activeInput.value.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }, 100)
  }
}

function handleFocusOut() {
  activeInput.value = null
}

// 滚动元素到可见区域
function scrollToVisible(event: FocusEvent) {
  const target = event.target as HTMLElement
  if (!target) return
  
  // iOS 需要更长的延迟等待键盘完全弹出
  setTimeout(() => {
    const rect = target.getBoundingClientRect()
    const keyboardHeight = 300 // 预估键盘高度
    const viewportHeight = window.innerHeight
    
    // 如果输入框被键盘遮挡，手动滚动
    if (rect.bottom > viewportHeight - keyboardHeight) {
      const scrollTop = window.pageYOffset + rect.top - (viewportHeight - keyboardHeight) + 100
      window.scrollTo({
        top: scrollTop,
        behavior: 'smooth'
      })
    }
  }, 300)
}

function step(value: number, delta: number, min: number, max: number) {
  const v = value + delta
  return Math.min(max, Math.max(min, Math.round(v * 10) / 10))
}

function inc(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  const index = symbols.value.indexOf(symbol)
  if (index === -1) return
  
  strategyStore.updateSymbol(
    index,
    { [key]: step(symbol[key], 0.1, 0.1, 2.0) }
  )
}

function dec(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  const index = symbols.value.indexOf(symbol)
  if (index === -1) return
  
  strategyStore.updateSymbol(
    index,
    { [key]: step(symbol[key], -0.1, 0.1, 2.0) }
  )
}

let paramTimer: ReturnType<typeof setInterval> | null = null

function startParamRepeat(
  symbol: SymbolConfig,
  key: 'liquidity' | 'trend' | 'volatility',
  delta: number
) {
  const fn = delta > 0 ? inc : dec
  fn(symbol, key)
  paramTimer = setInterval(() => fn(symbol, key), 200)
}

function stopParamRepeat() {
  if (paramTimer) {
    clearInterval(paramTimer)
    paramTimer = null
  }
}

function remove(i: number) {
  showConfirmDialog({
    title: '确认删除',
    message: '确定删除该品种？',
  })
    .then(() => {
      strategyStore.removeSymbol(i)
      showToast('已删除')
      // 如果删除后没有品种了，跳回第一页
      if (symbols.value.length === 0) {
        currentPage.value = 1
      } else if (currentPage.value > totalPages.value) {
        // 如果当前页面超出范围，跳转到最后一页
        currentPage.value = totalPages.value
      }
    })
    .catch(() => {})
}

function openAdd() {
  newSymbol.value = {
    code: '',
    market: 'future',
    liquidity: 1.0,
    trend: 1.0,
    volatility: 1.0,
    enabled: false,
    mode: 'sim', // 默认模拟盘
    risk: {
      max_position: 10,
      stop_loss: 2,
      take_profit: 5
    }
  }
  showAddModal.value = true
}

function confirmAdd() {
  const s = newSymbol.value
  // 表单校验
  if (!s.code?.trim()) {
    showToast('请输入品种代码')
    return
  }
  
  if (!s.market) {
    showToast('请选择市场')
    return
  }
  
  let code = s.code.trim()
  
  // 品种代码格式校验
  if (s.market === 'stock') {
    // 股票代码格式校验：6位数字或6位数字.SH/.SZ
    if (!/^\d{6}([.]SH|[.]SZ)?$/.test(code)) {
      showToast('股票代码格式不正确，请输入6位数字，如600000')
      return
    }
    
    // 自动处理股票代码后缀
    if (!code.includes('.')) {
      // 6开头的股票默认为上海交易所
      if (code.startsWith('6')) {
        code += '.SH'
      } else {
        // 其他开头的股票默认为深圳交易所
        code += '.SZ'
      }
    }
  } else if (s.market === 'future') {
    // 期货代码格式校验：字母+数字，如rb2605
    if (!/^[a-zA-Z]+\d+$/.test(code)) {
      showToast('期货代码格式不正确，请输入字母+数字，如rb2605')
      return
    }
    
    // 验证期货合约月份格式（支持 3 位或 4 位年月；末尾 2 位为月份）
    const digitsMatch = code.match(/\d{3,4}$/)
    if (!digitsMatch) {
      showToast('期货合约代码格式不正确，应以3-4位数字结尾')
      return
    }
    const digits = digitsMatch[0]
    const month = parseInt(digits.substring(digits.length - 2))
    if (month < 1 || month > 12) {
      showToast('期货合约月份格式不正确，月份应为1-12')
      return
    }
  }
  
  // 检查品种是否已配置
  const existingSymbol = symbols.value.find(sym => sym.code === code && sym.market === s.market)
  if (existingSymbol) {
    showToast('该品种已配置，请勿重复添加')
    return
  }
  
  strategyStore.addSymbol({
    code: code,
    market: s.market || 'future',
    liquidity: s.liquidity ?? 1.0,
    trend: s.trend ?? 1.0,
    volatility: s.volatility ?? 1.0,
    enabled: false,
    mode: 'sim',
    risk: {
      max_position: 10,
      stop_loss: 2,
      take_profit: 5
    }
  })
  showAddModal.value = false
  showToast('添加成功')
  // 跳转到新添加的品种页面
  currentPage.value = totalPages.value
}

// 显示风险提示弹框
function showRiskDialog() {
  showConfirmDialog({
    title: '风险说明',
    messageAlign: 'left',
    width: '320px',
    message: h('div', { style: { textAlign: 'left', lineHeight: '1.7', fontSize: '13px' } }, [
      h('div', { style: { marginBottom: '14px' } }, [
        h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '评分维度'),
        h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600' } }, '•'),
          ' 股票最大持仓：最高30分，持仓越大风险越高'
        ]),
        h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600' } }, '•'),
          ' 期货最大持仓：最高40分，持仓越大风险越高'
        ]),
        h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600' } }, '•'),
          ' 每日亏损限额：最高30分，限额越小风险越高'
        ]),
        h('div', { style: { color: '#475569' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600' } }, '•'),
          ' 品种数量：最多10分，超过5个品种后风险增加'
        ])
      ]),
      h('div', { style: { marginTop: '16px', paddingTop: '14px', borderTop: '1px solid #e2e8f0' } }, [
        h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '风险等级含义'),
        h('div', { style: { color: '#10b981', marginBottom: '6px', fontWeight: '500' } }, [
          h('span', { style: { marginRight: '8px' } }, '●'),
          '低风险：<30分，建议保守型投资者'
        ]),
        h('div', { style: { color: '#f59e0b', marginBottom: '6px', fontWeight: '500' } }, [
          h('span', { style: { marginRight: '8px' } }, '●'),
          '中风险：30-60分，建议稳健型投资者'
        ]),
        h('div', { style: { color: '#f97316', marginBottom: '6px', fontWeight: '500' } }, [
          h('span', { style: { marginRight: '8px' } }, '●'),
          '高风险：60-80分，建议激进型投资者'
        ]),
        h('div', { style: { color: '#ef4444', fontWeight: '500' } }, [
          h('span', { style: { marginRight: '8px' } }, '●'),
          '极高风险：>80分，不建议普通投资者'
        ])
      ])
    ]),
    confirmButtonText: '确定',
    showCancelButton: false,
    closeOnClickOverlay: true
  })
}

// 计算风险等级
function calculateRiskLevel() {
  let riskScore = 0
  
  // 股票最大持仓风险（最高30分）
  if (riskConfig.value.max_position_stock !== undefined) {
    const stockRisk = Math.min(riskConfig.value.max_position_stock / 50 * 30, 30)
    riskScore += stockRisk
  }
  
  // 期货最大持仓风险（最高40分）
  if (riskConfig.value.max_position_future !== undefined) {
    const futureRisk = Math.min(riskConfig.value.max_position_future / 30 * 40, 40)
    riskScore += futureRisk
  }
  
  // 每日亏损限额风险（最高30分，限额越小风险越低）
  if (riskConfig.value.daily_loss_limit !== undefined) {
    const lossRisk = Math.max(30 - Math.min(riskConfig.value.daily_loss_limit / 5000 * 30, 30), 0)
    riskScore += lossRisk
  }
  
  // 品种数量风险（最多10个品种，超过5个开始增加风险）
  const symbolCount = symbols.value.length
  if (symbolCount > 5) {
    const symbolRisk = Math.min((symbolCount - 5) * 2, 10)
    riskScore += symbolRisk
  }
  
  const finalScore = Math.min(riskScore, 100)
  return finalScore
}

// 获取风险等级样式类
function getRiskLevelClass() {
  const riskScore = calculateRiskLevel()
  if (riskScore < 30) return 'risk-low'
  if (riskScore < 70) return 'risk-medium'
  return 'risk-high'
}

// 获取风险等级宽度
function getRiskLevelWidth() {
  return Math.min(calculateRiskLevel(), 100)
}

// 获取风险等级文本
function getRiskLevelText() {
  const riskScore = calculateRiskLevel()
  if (riskScore < 30) return '低风险'
  if (riskScore < 70) return '中风险'
  return '高风险'
}

async function onPasswordConfirm(pwd: string) {
  showPassword.value = false
  try {
    const { data } = await putStrategies(
      {
        symbols: symbols.value,
        risk: riskConfig.value,
      },
      pwd
    )
    if (data.code === 0) {
      showToast('操作成功')
      router.replace('/home')
    } else {
      showToast(data.msg || '保存失败')
    }
  } catch (error) {
    console.error('保存配置失败:', error)
    showToast('请求失败')
  }
}

function save() {
  showPassword.value = true
}

// 监听弹窗显示状态
watch([showPassword, showAddModal], (values) => {
  const anyModalVisible = values.some(v => v)
  if (anyModalVisible) {
    modal?.show()
  } else {
    modal?.hide()
  }
})
</script>

<template>
  <div class="page" :class="{ 'keyboard-active': isKeyboardActive }">
    <div class="header">
      <span class="header-icon" @click="router.replace('/home')">←</span>
      <span class="header-title">品种配置</span>
      <span class="header-icon" @click="save" data-tooltip="保存配置">💾</span>
    </div>
    
    <!-- 加载状态 -->
    <LoadingComponent v-if="isLoading" text="加载配置数据..." />
    
    <!-- 错误提示 -->
    <div v-else-if="errorMsg" class="error-container">
      <div class="error-icon">⚠️</div>
      <div class="error-text">{{ errorMsg }}</div>
      <button class="error-retry" @click="initData()">重试</button>
    </div>

    <!-- 空状态 -->
    <div v-else-if="symbols.length === 0" class="empty-state">
      <div class="empty-icon">📊</div>
      <div class="empty-title">暂无品种配置</div>
      <div class="empty-subtitle">点击下方按钮添加交易品种</div>
    </div>

    <!-- 轮播容器 -->
    <div v-else class="carousel-container">
      <!-- 轮播内容 -->
      <div 
        class="carousel-content"
        :style="{ transform: `translateX(-${currentPage - 1}00%)` }"
      >
        <div 
          v-for="(page, pageIndex) in paginatedSymbols" 
          :key="pageIndex"
          class="carousel-page"
        >
          <div 
            v-for="(sym, i) in page" 
            :key="i"
            class="symbol-card"
          >
            <div class="card-header">
              <div class="header-left">
                <span class="market-badge">{{ sym.market === 'stock' ? '股票' : '期货' }}</span>
                <span class="code-value">{{ sym.code }}</span>
              </div>
              <span class="delete-icon" @click="() => remove(i + pageIndex * itemsPerPage)">🗑️</span>
            </div>
            <div class="param-section">
              <div class="param-row">
                <span class="param-label">流动性</span>
                <div class="param-control">
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'liquidity', -0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'liquidity', -0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >−</button>
                  <span class="param-value">{{ sym.liquidity }}</span>
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'liquidity', 0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'liquidity', 0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >+</button>
                </div>
              </div>
              <div class="param-row">
                <span class="param-label">趋势性</span>
                <div class="param-control">
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'trend', -0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'trend', -0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >−</button>
                  <span class="param-value">{{ sym.trend }}</span>
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'trend', 0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'trend', 0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >+</button>
                </div>
              </div>
              <div class="param-row">
                <span class="param-label">波动性</span>
                <div class="param-control">
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'volatility', -0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'volatility', -0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >−</button>
                  <span class="param-value">{{ sym.volatility }}</span>
                  <button
                    type="button"
                    class="param-btn"
                    @mousedown="startParamRepeat(sym, 'volatility', 0.1)"
                    @mouseup="stopParamRepeat"
                    @mouseleave="stopParamRepeat"
                    @touchstart.prevent="startParamRepeat(sym, 'volatility', 0.1)"
                    @touchend="stopParamRepeat"
                    @touchcancel="stopParamRepeat"
                  >+</button>
                </div>
              </div>
              <!-- 风险控制参数 -->
              <div class="risk-section">
                <div class="risk-section-title">风险控制</div>
                <div class="risk-params-grid">
                  <div class="risk-param-item">
                    <span class="risk-param-label">最大持仓</span>
                    <input
                      type="text"
                      inputmode="numeric"
                      class="risk-param-input"
                      :value="sym.risk?.max_position || 10"
                      @input="(e) => {
                        const value = e.target.value.trim();
                        if (value === '') return;
                        const num = Number(value);
                        if (!isNaN(num) && num >= 1 && num <= 100) {
                          strategyStore.updateSymbol(i + pageIndex * itemsPerPage, {
                            risk: { ...sym.risk, max_position: num }
                          });
                        }
                      }"
                    />
                    <span class="risk-param-unit">{{ sym.market === 'stock' ? '股' : '手' }}</span>
                  </div>
                  <div class="risk-param-item">
                    <span class="risk-param-label">止损(%)</span>
                    <input
                      type="text"
                      inputmode="decimal"
                      class="risk-param-input"
                      :value="sym.risk?.stop_loss || 2"
                      @input="(e) => {
                        const value = e.target.value.trim();
                        if (value === '') return;
                        const num = Number(value);
                        if (!isNaN(num) && num >= 0.1 && num <= 50) {
                          strategyStore.updateSymbol(i + pageIndex * itemsPerPage, {
                            risk: { ...sym.risk, stop_loss: num }
                          });
                        }
                      }"
                    />
                  </div>
                  <div class="risk-param-item">
                    <span class="risk-param-label">止盈(%)</span>
                    <input
                      type="text"
                      inputmode="decimal"
                      class="risk-param-input"
                      :value="sym.risk?.take_profit || 5"
                      @input="(e) => {
                        const value = e.target.value.trim();
                        if (value === '') return;
                        const num = Number(value);
                        if (!isNaN(num) && num >= 0.1 && num <= 100) {
                          strategyStore.updateSymbol(i + pageIndex * itemsPerPage, {
                            risk: { ...sym.risk, take_profit: num }
                          });
                        }
                      }"
                    />
                  </div>
                </div>
              </div>
            </div>
            <div class="controls-row">
              <div class="control-item">
                <div class="mode-switch" role="group" aria-label="交易模式选择">
                  <button 
                    class="mode-btn" 
                    :class="{ active: sym.mode === 'sim' }"
                    @click="strategyStore.updateSymbol(i + pageIndex * itemsPerPage, { mode: 'sim' })"
                    :aria-pressed="sym.mode === 'sim'"
                    aria-label="模拟模式"
                  >
                    模拟
                  </button>
                  <button 
                    class="mode-btn" 
                    :class="{ active: sym.mode === 'real', disabled: !hasRealAccount }"
                    @click="() => {
                      if (hasRealAccount) {
                        showConfirmDialog({
                          title: '切换到实盘模式',
                          message: '实盘交易存在风险，请确认是否切换到实盘模式？',
                        }).then(() => {
                          strategyStore.updateSymbol(i + pageIndex * itemsPerPage, { mode: 'real' })
                        }).catch(() => {})
                      } else {
                        showToast('请先绑定实盘账户')
                      }
                    }"
                    :aria-pressed="sym.mode === 'real'"
                    :aria-disabled="!hasRealAccount"
                    aria-label="实盘模式"
                  >
                    实盘
                  </button>
                </div>
              </div>
              <div class="control-item">
                <div class="custom-switch"
                  :class="{ 'active': sym.enabled }"
                  @click="strategyStore.updateSymbol(i + pageIndex * itemsPerPage, { enabled: !sym.enabled })"
                  role="switch"
                  :aria-checked="sym.enabled"
                  aria-label="启用状态"
                >
                  <div class="switch-slider">
                    <span class="switch-text">{{ sym.enabled ? '启用' : '禁用' }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 左右切换按钮 -->
      <button 
        class="carousel-btn prev"
        @click="prevPage"
        :disabled="currentPage === 1"
      >
        ←
      </button>
      <button 
        class="carousel-btn next"
        @click="nextPage"
        :disabled="currentPage === totalPages"
      >
        →
      </button>
    </div>

    <!-- 页面指示器 -->
    <div v-if="totalPages > 1" class="page-indicators">
      <span 
        v-for="page in totalPages" 
        :key="page"
        class="page-indicator"
        :class="{ active: currentPage === page }"
        @click="goToPage(page)"
      ></span>
    </div>

    <button class="btn-secondary" @click="openAdd">+ 添加品种</button>

    <div class="card risk-card">
      <div class="risk-header">
        ⚡ 风控设置
      </div>
      <!-- 风险等级指示 -->
      <div class="risk-level-indicator">
        <div class="risk-level-label">风险等级</div>
        <div class="risk-level-content">
          <div class="risk-level-bars">
            <div 
              class="risk-level-bar" 
              :class="getRiskLevelClass()"
              :style="{ width: getRiskLevelWidth() + '%' }"
            ></div>
          </div>
          <div class="risk-level-text">{{ getRiskLevelText() }}</div>
        </div>
        <span 
          class="risk-tip-icon" 
          title="风险说明" 
          @click="showRiskDialog"
          role="button"
          aria-label="查看风险等级计算说明"
          tabindex="0"
          @keydown.enter="showRiskDialog"
        >
          ?
        </span>
      </div>
      
      <!-- 风险提示 -->
      <div class="risk-warning" v-if="calculateRiskLevel() > 70">
        <div class="risk-warning-icon">⚠️</div>
        <div class="risk-warning-text">当前风险等级较高，请谨慎操作</div>
      </div>
      
      <div class="risk-row">
        <span class="risk-label">股票最大持仓(手)</span>
        <input
          :value="riskConfig.max_position_stock"
          @input="(e) => {
            const value = e.target.value.trim();
            if (value === '') return;
            const num = Number(value);
            if (!isNaN(num) && num >= 1 && num <= 100) {
              strategyStore.updateRisk({ max_position_stock: num });
            }
          }"
          type="text"
          inputmode="numeric"
          class="risk-input"
          @focus="scrollToVisible"
        />
        <div class="risk-preview" v-if="riskConfig.max_position_stock">
          约 {{ riskConfig.max_position_stock * 100 }} 股
        </div>
      </div>
      <div class="risk-row">
        <span class="risk-label">期货最大持仓(手)</span>
        <input
          :value="riskConfig.max_position_future"
          @input="(e) => {
            const value = e.target.value.trim();
            if (value === '') return;
            const num = Number(value);
            if (!isNaN(num) && num >= 1 && num <= 100) {
              strategyStore.updateRisk({ max_position_future: num });
            }
          }"
          type="text"
          inputmode="numeric"
          class="risk-input"
          @focus="scrollToVisible"
        />
        <div class="risk-preview" v-if="riskConfig.max_position_future">
          {{ riskConfig.max_position_future }} 张合约
        </div>
      </div>
      <div class="risk-row">
        <span class="risk-label">每日亏损限额(元)</span>
        <input
          :value="riskConfig.daily_loss_limit"
          @input="(e) => {
            const value = e.target.value.trim();
            if (value === '') return;
            const num = Number(value);
            if (!isNaN(num) && num >= 0) {
              strategyStore.updateRisk({ daily_loss_limit: num });
            }
          }"
          type="text"
          inputmode="numeric"
          class="risk-input"
          @focus="scrollToVisible"
        />
        <div class="risk-preview" v-if="riskConfig.daily_loss_limit">
          停止交易
        </div>
      </div>
    </div>

    <PasswordConfirmDialog
      :show="showPassword"
      title="输入密码保存配置"
      @confirm="onPasswordConfirm"
      @cancel="showPassword = false"
    />

    <van-popup v-model:show="showAddModal" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" :lock-scroll="true" :style="popupStyle">
      <div class="modal modal-scrollable" :style="dialogStyle">
        <!-- 弹框头部 -->
        <div class="modal-header">
          <div class="modal-title">添加品种</div>
          <div class="modal-close" @click="showAddModal = false">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M18 6L6 18" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M6 6L18 18" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </div>
        </div>
        
        <!-- 弹框内容 -->
        <div class="modal-content">
          <div class="step-panel">
            <div class="modal-field">
              <div class="modal-label">市场</div>
              <select v-model="newSymbol.market" class="modal-input">
                <option value="stock">股票</option>
                <option value="future">期货</option>
              </select>
            </div>
            <div class="modal-field">
              <div class="modal-label">品种代码</div>
              <input v-model="newSymbol.code" class="modal-input" :placeholder="newSymbol.market === 'stock' ? '例如 600000' : '例如 rb2605'" />
            </div>
            <div class="modal-hint">
              提示：添加成功后，您可以在页面上修改其他参数
            </div>
          </div>
        </div>
        
        <!-- 操作按钮 -->
        <div class="modal-buttons">
          <div class="modal-btn confirm" @click="confirmAdd">确认添加</div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped>
/* 头部样式 */
.header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 100;
  width: 100%;
  max-width: 390px;
  margin: 0 auto;
  flex-shrink: 0;
  transition: all var(--transition-normal);
  background: var(--color-bg-overlay);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  box-shadow: var(--shadow-header);
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
  padding: var(--space-md);
  padding-top: calc(var(--space-md) + var(--safe-area-inset-top));
}

.header-title {
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.5px;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  transition: all 0.2s ease;
}

.header-icon {
  font-size: 22px;
  color: #4b5565;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background: #f0f4fa;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.2, 0.9, 0.3, 1);
  box-shadow: 0 2px 6px rgba(0,0,0,0.02);
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.94);
  box-shadow: 0 4px 8px rgba(0,0,0,0.04);
}



/* 删除图标 */
.delete-icon {
  color: #ef4444;
  font-size: 20px;
  padding: 6px;
  border-radius: 50%;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
}

.delete-icon:active {
  background: #fee2e2;
  transform: scale(0.9);
}

/* 品种卡片 */
.symbol-card {
  background: #ffffff;
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 12px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.symbol-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.symbol-card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.market-badge {
  padding: 3px 12px;
  border-radius: 30px;
  font-size: 11px;
  font-weight: 600;
  background: #eef2ff;
  color: #2563eb;
  transition: all 0.2s;
}

/* 模式标签（已废弃，保留以确保兼容性） */
.mode-badge {
  padding: 3px 10px;
  border-radius: 40px;
  font-size: 10px;
  font-weight: 600;
  margin-left: 6px;
  transition: all 0.2s;
}

.mode-badge.mode-sim {
  background: #dbeafe;
  color: #1e40af;
}

.mode-badge.mode-real {
  background: #fee2e2;
  color: #b91c1c;
}

.code-value {
  font-weight: 700;
  font-size: 18px;
  color: #0f172a;
  letter-spacing: -0.3px;
}






/* 参数行 */
.param-row {
  display: flex;
  align-items: center;
  margin-bottom: 12px;
}

.param-label {
  width: 50px;
  font-size: 14px;
  color: #64748b;
  font-weight: 500;
}

.param-control {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f8fafc;
  border-radius: 30px;
  padding: 4px;
  border: 1px solid #e2e8f0;
  transition: all 0.2s;
}

.param-control:focus-within {
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
}

.param-btn {
  width: 36px;
  height: 36px;
  border: none;
  background: white;
  border-radius: 50%;
  font-size: 16px;
  font-weight: 600;
  color: #2563eb;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0,0,0,0.04);
  transition: background 0.15s;
  -webkit-tap-highlight-color: transparent;
  -webkit-appearance: none;
  appearance: none;
  display: flex;
  align-items: center;
  justify-content: center;
}

.param-btn:active {
  background: #eef2ff;
}

.param-value {
  font-weight: 700;
  min-width: 40px;
  text-align: center;
  color: #0f172a;
  font-family: 'SF Mono', 'Menlo', 'Consolas', monospace;
  font-size: 15px;
}

/* 风险控制部分 */
.risk-section {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid #f1f5f9;
}

.risk-section-title {
  font-size: 13px;
  font-weight: 600;
  color: #475569;
  margin-bottom: 10px;
}

.risk-params-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.risk-param-item {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.risk-param-label {
  font-size: 11px;
  color: #64748b;
  font-weight: 500;
  text-align: center;
}

.risk-param-input {
  width: 100%;
  padding: 6px 8px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  text-align: center;
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  background: #ffffff;
  transition: all 0.2s;
}

.risk-param-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
}

.risk-param-unit {
  font-size: 10px;
  color: #94a3b8;
  text-align: center;
  margin-top: 1px;
}

/* 控制行 */
.controls-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  border-top: 1px solid #f1f5f9;
}

.controls-row .control-item:first-child {
  margin-right: auto;
}

.controls-row .control-item:last-child {
  margin-left: auto;
  text-align: right;
}

.control-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.control-label {
  font-weight: 600;
  color: #0f172a;
  font-size: 13px;
}

/* 自定义开关 */
.custom-switch {
  position: relative;
  width: 56px;
  height: 32px;
  background: var(--color-border);
  border-radius: 32px;
  cursor: pointer;
  transition: all var(--transition-normal);
  display: flex;
  align-items: center;
  padding: 2px;
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.1);
  border: 1px solid var(--color-border);
}

.custom-switch:hover {
  transform: scale(1.05);
}

.custom-switch:active {
  transform: scale(0.95);
}

.custom-switch.active {
  background: linear-gradient(135deg, var(--color-primary), var(--color-primary-accent));
  border-color: var(--color-primary);
  box-shadow: 0 0 0 8px rgba(37,99,235,0.1);
}

.switch-slider {
  position: relative;
  width: 28px;
  height: 28px;
  background: white;
  border-radius: 50%;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(0,0,0,0.15);
}

.custom-switch.active .switch-slider {
  transform: translateX(24px);
  box-shadow: 0 4px 12px rgba(37,99,235,0.3);
  transform: translateX(24px) scale(1.05);
}

.custom-switch:active .switch-slider {
  transform: scale(0.95);
}

.custom-switch.active:active .switch-slider {
  transform: translateX(24px) scale(0.95);
}

.switch-text {
  font-size: 10px;
  font-weight: 600;
  color: #64748b;
  transition: color 0.3s ease;
  white-space: nowrap;
  text-align: center;
}

.custom-switch.active .switch-text {
  color: white;
}

/* 开关行（已废弃，保留以确保兼容性） */
.switch-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 0;
  border-top: 1px solid #f1f5f9;
}

.switch-label {
  font-weight: 600;
  color: #0f172a;
  font-size: 16px;
}

/* 模式切换 */
.mode-switch {
  display: flex;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  overflow: hidden;
  background: #f1f5f9;
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.05);
}

.mode-btn {
  padding: 6px 16px;
  border: none;
  background: transparent;
  font-size: 14px;
  font-weight: 500;
  color: #64748b;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
}

.mode-btn.active {
  background: white;
  color: #2563eb;
  font-weight: 600;
  box-shadow: 0 2px 8px rgba(0,0,0,0.08);
}

.mode-btn:first-child {
  border-top-left-radius: 18px;
  border-bottom-left-radius: 18px;
}

.mode-btn:last-child {
  border-top-right-radius: 18px;
  border-bottom-right-radius: 18px;
}

.mode-btn:hover:not(.active):not(.disabled) {
  background: #f1f5f9;
  transform: translateY(-1px);
}

.mode-btn:active:not(.active):not(.disabled) {
  background: #e2e8f0;
  transform: translateY(0);
}

.mode-btn.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.mode-btn.disabled:hover,
.mode-btn.disabled:active {
  background: transparent;
  transform: none;
}

/* 添加按钮 */
.btn-secondary {
  background: #ffffff;
  color: #2563eb;
  padding: var(--space-xs);
  border-radius: var(--radius-btn);
  text-align: center;
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-md);
  cursor: pointer;
  border: 1px solid #d9e6f2;
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  transition: all var(--transition-normal);
  width: 100%;
  margin-top: var(--space-xs);
  margin-bottom: var(--space-xs);
  -webkit-tap-highlight-color: transparent;
  position: relative;
  overflow: hidden;
}

.btn-secondary:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 20px -8px rgba(37, 99, 235, 0.5);
  border-color: #2563eb;
}

.btn-secondary:active {
  transform: scale(0.97) translateY(-1px);
  box-shadow: 0 6px 16px -6px rgba(37, 99, 235, 0.6);
  background: #f1f5f9;
}

/* 风控设置 */
.risk-card {
  background: #ffffff;
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 0;
  margin-top: var(--space-xs);
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.risk-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.risk-card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.risk-header {
  font-weight: 700;
  color: #0f172a;
  margin-top: 8px;
  margin-bottom: 16px;
  font-size: 18px;
  display: flex;
  align-items: center;
  gap: 6px;
}

/* 风险等级指示 */
.risk-level-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: nowrap;
}

.risk-level-label {
  font-size: 12px;
  color: #475569;
  font-weight: 500;
  white-space: nowrap;
  flex: 0 0 auto;
  min-width: 60px;
}

.risk-level-content {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  margin-left: -4px;
}

.risk-level-bars {
  flex: 1;
  height: 8px;
  background: #f3f4f6;
  border-radius: 4px;
  overflow: hidden;
  min-width: 140px;
}

.risk-level-bar {
  height: 100%;
  border-radius: 4px;
  transition: width 0.3s ease, background-color 0.3s ease;
}

.risk-level-bar.risk-low {
  background: #10b981;
}

.risk-level-bar.risk-medium {
  background: #f59e0b;
}

.risk-level-bar.risk-high {
  background: #ef4444;
}

.risk-level-text {
  font-size: 11px;
  font-weight: 500;
  color: #6b7280;
  white-space: nowrap;
  flex: 0 0 auto;
  min-width: 50px;
  text-align: right;
}



.risk-tip-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #f1f5f9;
  color: #94a3b8;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  margin-left: 8px;
  user-select: none;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  border: 1px solid #e2e8f0;
  flex-shrink: 0;
}

.risk-tip-icon:hover {
  background: #e2e8f0;
  color: #64748b;
  border-color: #cbd5e1;
  transform: scale(1.1);
}

.risk-tip-icon:active {
  background: #cbd5e1;
  transform: scale(0.95);
}

.risk-tip-icon:focus {
  outline: 2px solid #3b82f6;
  outline-offset: 2px;
}

@keyframes fadeInScale {
  from {
    opacity: 0;
    transform: scale(0.8);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}

.risk-tip-icon {
  animation: fadeInScale 0.3s ease;
}

/* 风险预览 */
.risk-preview {
  font-size: 12px;
  color: #6b7280;
  white-space: nowrap;
  flex: 0 0 auto;
  min-width: 90px;
  text-align: right;
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 风险提示 */
.risk-warning {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  background: #fffbeb;
  border: 1px solid #fef3c7;
  border-radius: 8px;
  margin-bottom: 16px;
  animation: fadeIn 0.3s ease-out;
}

.risk-warning-icon {
  font-size: 16px;
  flex-shrink: 0;
}

.risk-warning-text {
  font-size: 12px;
  color: #92400e;
  font-weight: 500;
  line-height: 1.4;
  flex: 1;
}

.risk-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
  flex-wrap: nowrap;
}

.risk-row:last-child {
  margin-bottom: 0;
}

.risk-label {
  color: #475569;
  font-weight: 500;
  font-size: 12px;
  white-space: nowrap;
  flex: 0 0 auto;
  min-width: 90px;
}

.risk-input {
  flex: 0 0 auto;
  width: 120px;
  padding: 8px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  text-align: center;
  background: #ffffff;
  font-weight: 600;
  font-size: 12px;
  color: var(--color-text-primary);
  transition: all var(--transition-normal);
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: var(--font-family);
}

.risk-input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
  background: var(--color-bg-white);
}

/* 模态框样式已移至 design-tokens.css */

/* 两列布局 */
.modal-field-row {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.modal-field.half {
  flex: 1;
}

.modal-field.half .modal-input {
  width: 100%;
}

select.modal-input {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  padding-right: 36px;
  cursor: pointer;
  transition: all var(--transition-normal);
}

select.modal-input:focus {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%232563eb' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.1);
}

select.modal-input:hover {
  border-color: var(--color-primary-light);
}

/* 覆盖 van-popup 样式 */
:deep(.van-popup) {
  z-index: 2000;
}

/* 模态框基础样式 */
.modal {
  animation: fadeIn 0.3s ease-out;
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

/* 模态框输入框样式 */
.modal-input {
}

/* 模态框按钮样式 */
.modal-btn {
}

/* 弹框头部样式 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.modal-title {
  font-size: 18px;
  font-weight: 700;
  color: #1e293b;
}

.modal-close {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #f1f5f9;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.modal-close:hover {
  background: #e2e8f0;
}

.modal-close:active {
  transform: scale(0.95);
}

/* 可滚动弹框 */
.modal-scrollable {
  max-height: 75vh;
  display: flex;
  flex-direction: column;
}

.modal-content {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
  margin-bottom: 12px;
}

/* 步骤标题 */
.step-title {
  font-size: 16px;
  font-weight: 700;
  color: #1e293b;
  margin-bottom: 16px;
}

/* 步骤内容样式 */
.step-panel {
}

/* 按钮样式 */
.modal-btn {
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  font-weight: 600;
  font-size: 14px;
  text-align: center;
  cursor: pointer;
  border: none;
  padding: 12px 0;
  flex: 1;
  position: relative;
}

.modal-btn::before {
  content: '';
  position: absolute;
  top: 0;
  left: -100%;
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.2), transparent);
}

.modal-btn:hover::before {
  left: 100%;
}

.modal-btn:active {
  transform: scale(0.96);
}

.modal-btn.confirm {
  background: linear-gradient(145deg, #2563eb, #3b82f6);
  color: white;
  box-shadow: 0 4px 16px rgba(37, 99, 235, 0.3);
}

.modal-btn.confirm:hover {
  background: linear-gradient(145deg, #1d4ed8, #2563eb);
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4);
  transform: translateY(-2px);
}

.modal-btn.cancel {
  background: #f1f5f9;
  color: #475569;
  margin-right: 12px;
}

.modal-btn.cancel:hover {
  background: #e2e8f0;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  transform: translateY(-2px);
}

/* 提示文字样式 */
.modal-hint {
  font-size: 12px;
  color: #64748b;
  margin-top: 12px;
  padding: 8px 12px;
  background: #f8fafc;
  border-radius: 8px;
  line-height: 1.4;
}

/* 按钮布局调整 */
.modal-buttons {
  display: flex;
  gap: 10px;
  margin-top: 20px;
  flex-wrap: wrap;
}

.modal-buttons .modal-btn {
  flex: 1;
  min-width: 120px;
}

/* 响应式调整 */
@media screen and (max-width: 390px) {
  .modal-header {
    margin-bottom: 12px;
  }
  
  .modal-title {
    font-size: 16px;
  }
  
  .step-title {
    font-size: 14px;
    margin-bottom: 12px;
  }
  
  .modal-content {
    margin-bottom: 8px;
  }
  
  .modal-buttons {
    margin-top: 16px;
    gap: 8px;
  }
  
  .modal-btn {
    padding: 12px;
    font-size: 14px;
  }
}

@media (min-height: 812px) {
  /* 大屏幕设备 */
  .modal-scrollable {
    max-height: 85vh;
  }
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="number"] {
    -webkit-appearance: textfield;
  }
  
  input[type="number"]::-webkit-inner-spin-button,
  input[type="number"]::-webkit-outer-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }
  
  /* Improve button tap area */
  .param-btn {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .content-wrapper {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Fix modal animation */
  .van-popup {
    -webkit-backdrop-filter: blur(12px);
    backdrop-filter: blur(12px);
  }
  
  /* Improve text rendering */
  .header-title,
  .code-value,
  .param-value,
  .modal-title,
  .risk-header {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
  
  /* Fix switch styling */
  .van-switch {
    --van-switch-size: 24px;
    --van-switch-on-background: var(--color-primary);
    --van-switch-off-background: var(--color-border);
  }
}

/* 轮播容器 */
.carousel-container {
  position: relative;
  overflow: hidden;
  margin: 0 -12px;
  padding: 0 12px;
  min-height: 280px;
  height: auto;
  padding-bottom: 0;
}

.carousel-content {
  display: flex;
  transition: transform 0.5s cubic-bezier(0.2, 0.9, 0.3, 1);
  perspective: 1200px;
}

/* 轮播页面进入和离开时的动画效果 */
.carousel-page {
  flex: 0 0 100%;
  padding: 0 6px;
  transform-style: preserve-3d;
  transition: transform 0.5s cubic-bezier(0.2, 0.9, 0.3, 1), opacity 0.5s ease;
}

/* 当页面在左侧时的样式 */
.carousel-page.prev {
  transform: translateX(-100%) rotateY(-15deg);
  opacity: 0.7;
}

/* 当页面在右侧时的样式 */
.carousel-page.next {
  transform: translateX(100%) rotateY(15deg);
  opacity: 0.7;
}

/* 当前页面的样式 */
.carousel-page.current {
  transform: translateX(0) rotateY(0);
  opacity: 1;
}

/* 轮播按钮 */
.carousel-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.9);
  color: #2563eb;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  transition: all 0.2s;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: center;
  -webkit-tap-highlight-color: transparent;
}

.carousel-btn.prev {
  left: 2px;
}

.carousel-btn.next {
  right: 2px;
}

.carousel-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.carousel-btn:active:not(:disabled) {
  background: #eef2ff;
  transform: translateY(-50%) scale(0.9);
}

/* 页面指示器 */
.page-indicators {
  display: flex;
  justify-content: center;
  gap: 6px;
  margin: 4px 0;
}

.page-indicator {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #e2e8f0;
  cursor: pointer;
  transition: all 0.2s;
}

.page-indicator.active {
  background: #2563eb;
  width: 20px;
  border-radius: 3px;
}

/* 空状态 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 300px;
  text-align: center;
  padding: 0 32px;
  margin: 32px 0;
}

.empty-icon {
  font-size: 64px;
  margin-bottom: 16px;
  opacity: 0.6;
}

.empty-title {
  font-size: 18px;
  font-weight: 600;
  color: #0f172a;
  margin-bottom: 8px;
}

.empty-subtitle {
  font-size: 14px;
  color: #64748b;
  line-height: 1.5;
}

/* 页面布局 */
.page {
  min-height: 100%;
  padding: 12px;
  background: #ffffff;
  font-family: var(--font-family);
  box-sizing: border-box;
  transition: all 0.3s ease;
  position: relative;
}



/* 错误提示 */
.error-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 300px;
  text-align: center;
  padding: 0 32px;
}

.error-icon {
  font-size: 48px;
  margin-bottom: 16px;
}

.error-text {
  font-size: 16px;
  color: #ef4444;
  font-weight: 500;
  margin-bottom: 24px;
  line-height: 1.5;
}

.error-retry {
  background: #2563eb;
  color: white;
  padding: 12px 32px;
  border-radius: 8px;
  font-weight: 600;
  font-size: 14px;
  cursor: pointer;
  border: none;
  transition: all 0.3s ease;
}

.error-retry:hover {
  background: #1d4ed8;
  transform: translateY(-2px);
}

.error-retry:active {
  transform: scale(0.97) translateY(-1px);
}

/* 键盘唤起时的样式 */
.page.keyboard-active {
  padding-bottom: 300px;
}

/* 优化输入框样式 */
input:focus,
select:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
  outline: none;
}

/* 避免iOS自动缩放 */
input,
select {
  font-size: 16px !important;
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    padding: 12px 16px;
    padding-top: calc(12px + env(safe-area-inset-top, 0px));
  }

  .header-title {
    font-size: var(--font-size-2xl);
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: var(--space-md);
  }
  
  .carousel-container {
    min-height: 300px;
    height: auto;
    margin: 0 -12px;
    padding: 0 12px;
    /* padding-bottom: 20px; */
  }
  
  .carousel-page {
    padding: 0 6px;
  }
  
  .carousel-btn {
    width: 40px;
    height: 40px;
    font-size: 18px;
  }
  
  .symbol-card {
    padding: 14px;
    margin-bottom: 10px;
  }
  
  .card-header {
    margin-bottom: 10px;
  }
  
  .header-left {
    gap: 6px;
  }
  
  .market-badge {
    padding: 2px 10px;
    font-size: 10px;
  }
  
  .code-value {
    font-size: 16px;
  }
  
  .param-row {
    margin-bottom: 8px;
  }
  
  .param-label {
    font-size: 12px;
  }
  
  .param-control {
    padding: 2px;
  }
  
  .param-btn {
    width: 28px;
    height: 28px;
    font-size: 16px;
  }
  
  .param-value {
    min-width: 32px;
    font-size: 13px;
  }
  
  .controls-row {
    padding: 10px 0;
  }
  
  .control-item {
    gap: 4px;
  }
  
  .custom-switch {
    width: 50px;
    height: 26px;
  }
  
  .switch-slider {
    width: 22px;
    height: 22px;
  }
  
  .switch-text {
    font-size: 9px;
  }
  
  .custom-switch.active .switch-slider {
    transform: translateX(24px);
  }
  
  .mode-btn {
    padding: 6px 14px;
    font-size: 13px;
  }
  
  .btn-secondary {
    padding: 14px;
    margin: 8px 0;
  }
  
  .risk-card {
    padding: 14px;
    margin-bottom: 8px;
  }
  
  .risk-header {
    font-size: 16px;
    margin-top: 6px;
    margin-bottom: 12px;
  }

  .risk-tip-icon {
    width: 14px;
    height: 14px;
    font-size: 10px;
    margin-left: 6px;
  }

  .risk-row {
    margin-bottom: 10px;
  }

  .risk-input {
    padding: 6px 10px;
    font-size: 14px;
  }
  
  .modal {
    padding: 16px 16px 32px;
  }
  
  .modal-title {
    font-size: 20px;
    margin-bottom: 20px;
  }
  
  .modal-field {
    margin-bottom: 16px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .modal-buttons {
    margin-top: 24px;
    gap: 12px;
  }
  
  .modal-btn {
    padding: 14px;
  }
  
  .page-indicators {
    margin: 12px 0;
  }
  
  .page-indicator {
    width: 6px;
    height: 6px;
  }
  
  .page-indicator.active {
    width: 18px;
  }
  
  /* 空状态响应式调整 */
  .empty-state {
    height: 250px;
    margin: 24px 0;
    padding: 0 24px;
  }
  
  .empty-icon {
    font-size: 56px;
    margin-bottom: 12px;
  }
  
  .empty-title {
    font-size: 16px;
  }
  
  .empty-subtitle {
    font-size: 13px;
  }
}
</style>
