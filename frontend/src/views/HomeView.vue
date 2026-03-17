<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { getAccountFuture, getAccountStock, getAccountSummary, getPositions, closePositions } from '../api/user'
import { getStrategies, startAllStrategies, pauseAllStrategies } from '../api/strategy'
import { useWebSocket, buildWsUrl, WebSocketStatus } from '../composables/useWebSocket'
import { useLoading } from '../composables/useLoading'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

// 路由实例
const router = useRouter()

// 状态变量
const modeLabel = ref('期货模拟') // 交易模式标签
const totalAsset = ref(0) // 总资产
const todayPnl = ref(0) // 今日盈亏
const strategyStatus = ref<'running' | 'paused'>('paused') // 策略状态
const positions = ref<Array<{ symbol?: string; direction?: string; volume?: number; unrealized_pnl?: number; mode?: string; [k: string]: unknown }>>([]) // 持仓列表
const selectedSymbols = ref<string[]>([]) // 选中的品种
const showPwd = ref(false) // 密码弹窗显示状态
const pwdFor = ref<'start' | 'pause' | 'close' | null>(null) // 密码验证用途
const error = ref('') // 错误信息
const wsStatus = ref<WebSocketStatus>('disconnected') // WebSocket连接状态
const positionListRef = ref<HTMLElement | null>(null) // 持仓列表引用

// 虚拟滚动相关
const itemsPerPage = ref(10) // 每页显示的持仓数量
const startIndex = ref(0) // 开始索引
const endIndex = ref(itemsPerPage.value) // 结束索引

// 加载状态管理
const { isLoading: loading, showLoading, hideLoading, withLoading } = useLoading()

// 交易模式映射
const modeMap: Record<string, string> = {
  'sim': '期货模拟',
  'real': '期货实盘',
  'stock_sim': '股票模拟',
  'stock_real': '股票实盘',
}

/**
 * 格式化金额
 * @param n 金额数值
 * @returns 格式化后的金额字符串
 */
function formatMoney(n: number) {
  return '¥' + n.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}
const todayPnlText = computed(() => {
  const n = todayPnl.value
  if (n >= 0) return '+' + n.toLocaleString('zh-CN')
  return n.toLocaleString('zh-CN')
})
const todayPnlClass = computed(() => (todayPnl.value >= 0 ? 'profit-positive' : 'profit-negative'))

// 优化WebSocket连接管理
const token = ref(localStorage.getItem('token') || '')
const { status: wsConnectionStatus, connected, connect, disconnect } = useWebSocket(
  buildWsUrl(token.value),
  (msg: { type?: string; data?: unknown }) => {
    if (msg?.type === 'account' && msg.data != null && typeof msg.data === 'object' && !Array.isArray(msg.data)) {
      const d = msg.data as { total_asset?: number; today_pnl?: number }
      if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
      if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
    }
    if (msg?.type === 'position' && Array.isArray(msg.data)) {
      positions.value = (msg.data as Array<{ symbol?: string; [k: string]: unknown }>) || []
    }
  },
  (status: WebSocketStatus) => {
    wsStatus.value = status
    if (status === 'error') {
      showToast('WebSocket连接失败，数据可能不是最新的')
    }
  }
)

async function refreshStrategyStatus() {
  try {
    const r = await getStrategies()
    if (r.data.code === 0 && r.data.data?.status) {
      strategyStatus.value = r.data.data.status === 'running' ? 'running' : 'paused'
    }
  } catch (error) {
    console.error('刷新策略状态失败:', error)
  }
  return strategyStatus.value
}

async function refreshPositions() {
  try {
    const r = await getPositions()
    if (r.data.code === 0 && Array.isArray(r.data.data)) {
      positions.value = r.data.data
    }
  } catch (error) {
    console.error('刷新持仓失败:', error)
  }
  return positions.value
}

function toggleStrategy() {
  if (strategyStatus.value === 'running') {
    pwdFor.value = 'pause'
    showPwd.value = true
  } else {
    pwdFor.value = 'start'
    showPwd.value = true
  }
}

async function onStrategyPwdConfirm(password: string) {
  showPwd.value = false
  const forWhat = pwdFor.value
  pwdFor.value = null
  
  try {
    await withLoading(async () => {
      if (forWhat === 'start') {
        const r = await startAllStrategies(password)
        if (r.data.code === 0) {
          strategyStatus.value = 'running'
          showToast('操作成功')
        } else showToast(r.data.msg || '操作失败')
      } else if (forWhat === 'pause') {
        const r = await pauseAllStrategies(password)
        if (r.data.code === 0) {
          strategyStatus.value = 'paused'
          showToast('操作成功')
        } else showToast(r.data.msg || '操作失败')
      }
    }, { message: '执行操作中...' })
  } catch (error) {
    console.error('策略操作失败:', error)
    showToast('操作失败')
  }
}

function togglePositionSelect(symbol: string) {
  const i = selectedSymbols.value.indexOf(symbol)
  if (i >= 0) selectedSymbols.value = selectedSymbols.value.filter((s) => s !== symbol)
  else selectedSymbols.value = [...selectedSymbols.value, symbol]
}

// 使用计算属性缓存持仓盈亏信息
const positionData = computed(() => {
  return positions.value.map(pos => {
    const pnl = pos.unrealized_pnl
    return {
      ...pos,
      pnlText: typeof pnl === 'number' ? (pnl >= 0 ? `+${pnl}` : String(pnl)) : '',
      pnlClass: typeof pnl === 'number' ? (pnl >= 0 ? 'profit-positive' : 'profit-negative') : ''
    }
  })
})

// 虚拟滚动 - 可见持仓列表
const visiblePositions = computed(() => {
  return positionData.value.slice(startIndex.value, endIndex.value)
})

// 处理滚动事件
function handleScroll() {
  if (!positionListRef.value) return
  
  const { scrollTop, clientHeight, scrollHeight } = positionListRef.value
  const scrollRatio = scrollTop / (scrollHeight - clientHeight)
  
  // 当滚动到20%时加载更多
  if (scrollRatio > 0.2 && endIndex.value < positionData.value.length) {
    startIndex.value = Math.max(0, endIndex.value - Math.floor(itemsPerPage.value / 2))
    endIndex.value = Math.min(positionData.value.length, endIndex.value + itemsPerPage.value)
  }
  // 当滚动到顶部时减少显示数量
  if (scrollRatio < 0.1 && startIndex.value > 0) {
    startIndex.value = Math.max(0, startIndex.value - itemsPerPage.value)
    endIndex.value = Math.min(positionData.value.length, startIndex.value + itemsPerPage.value)
  }
}

function openClosePwd() {
  if (selectedSymbols.value.length === 0) {
    showToast('请先选择要平仓的品种')
    return
  }
  pwdFor.value = 'close'
  showPwd.value = true
}

async function onClosePwdConfirm(password: string) {
  showPwd.value = false
  pwdFor.value = null
  
  try {
    await withLoading(async () => {
      const r = await closePositions(selectedSymbols.value, password)
      if (r.data.code === 0) {
        showToast('操作成功')
        selectedSymbols.value = []
        await refreshPositions()
      } else showToast(r.data.msg || '平仓失败')
    }, { message: '平仓中...' })
  } catch (error) {
    console.error('平仓操作失败:', error)
    showToast('平仓失败')
  }
}

async function onPwdConfirm(password: string) {
  if (pwdFor.value === 'close') await onClosePwdConfirm(password)
  else await onStrategyPwdConfirm(password)
}

onMounted(async () => {
  error.value = ''
  
  try {
    await withLoading(async () => {
      // 并行请求数据，提高加载速度
      const [futureRes, stockRes, summaryRes, strategyRes, positionsRes] = await Promise.all([
        getAccountFuture(),
        getAccountStock(),
        getAccountSummary(),
        refreshStrategyStatus(),
        refreshPositions()
      ])
      
      // 优先使用股票账户模式（如果已绑定）
      if (stockRes.data?.code === 0 && stockRes.data?.data?.account_id) {
        const stockMode = stockRes.data.data.mode === 'real' ? 'stock_real' : 'stock_sim'
        modeLabel.value = modeMap[stockMode] ?? '股票模拟'
      } else if (futureRes.data?.code === 0 && futureRes.data?.data?.mode) {
        modeLabel.value = modeMap[futureRes.data.data.mode] ?? futureRes.data.data.mode
      }
      
      if (summaryRes.data?.code === 0 && summaryRes.data?.data) {
        const d = summaryRes.data.data
        if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
        if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
      }
    })
  } catch (err) {
    console.error('初始化数据加载失败:', err)
    error.value = '数据加载失败，请稍后重试'
    showToast('数据加载失败，请稍后重试')
  }
  
  // 只有在有token的情况下才连接WebSocket
  if (token.value) {
    connect()
  }
  
  // 添加滚动事件监听器
  nextTick(() => {
    if (positionListRef.value) {
      positionListRef.value.addEventListener('scroll', handleScroll)
    }
  })
})

// 组件卸载时移除滚动事件监听器
onUnmounted(() => {
  if (positionListRef.value) {
    positionListRef.value.removeEventListener('scroll', handleScroll)
  }
})
</script>

<template>
  <div class="page home-page">
    <!-- 加载状态 -->
    <div v-if="loading" class="loading-overlay">
      <div class="loading-content">
        <div class="loading-spinner"></div>
        <div class="loading-text">加载中...</div>
      </div>
    </div>
    
    <!-- 错误提示 -->
    <div v-if="error" class="error-message">
      {{ error }}
      <button class="retry-button" @click="window.location.reload()">重试</button>
    </div>
    
    <div class="header">
      <span class="header-title">天行量化</span>
      <span class="header-icon" @click="router.push('/config')" data-tooltip="品种配置">⚙️</span>
    </div>
    <div class="mode-tag" :class="modeLabel.includes('实盘') ? 'live' : 'sim'"> {{ modeLabel }}</div>
    <div class="asset-card">
      <div class="asset-row">
        <span class="asset-label">总资产</span>
        <span class="asset-value">{{ formatMoney(totalAsset) }}</span>
      </div>
      <div class="asset-row">
        <span class="asset-label">今日盈亏</span>
        <span class="asset-value" :class="todayPnlClass">{{ todayPnlText }}</span>
      </div>
    </div>
    <div class="card switch-row">
      <span class="switch-label">策略总开关</span>
      <div
        class="ios-switch"
        :class="{ active: strategyStatus === 'running' }"
        role="button"
        tabindex="0"
        @click="toggleStrategy"
      />
    </div>
    <div class="section-title">
      <span>当前持仓</span>
      <span class="muted">{{ positions.length }} 笔</span>
    </div>
    <div class="card position-list" ref="positionListRef">
      <template v-if="positions.length">
        <div
          v-for="(pos, i) in visiblePositions"
          :key="(pos.symbol as string) ?? i"
          class="position-item"
          @click="togglePositionSelect((pos.symbol as string) ?? '')"
        >
          <input
            type="checkbox"
            class="position-checkbox"
            :checked="selectedSymbols.includes((pos.symbol as string) ?? '')"
            @change="togglePositionSelect((pos.symbol as string) ?? '')"
            @click.stop
          />
          <div class="pos-content">
            <div class="pos-left">
              <span class="symbol">{{ pos.symbol }}</span>
              <span class="direction-tag">{{ pos.direction === 'long' ? '多' : '空' }}</span>
              <span class="pos-detail">{{ pos.volume ?? 0 }}{{ pos.symbol?.length === 6 && /^\d+$/.test(pos.symbol) ? '股' : '手' }}</span>
              <span class="pos-mode-tag" :class="pos.mode === 'real' ? 'live' : 'sim'">
                {{ pos.mode === 'real' ? '实盘' : '模拟' }}
              </span>
            </div>
            <span v-if="pos.pnlText" class="pos-pnl" :class="pos.pnlClass">{{ pos.pnlText }}</span>
          </div>
        </div>
      </template>
      <div v-else class="muted position-empty">暂无持仓</div>
    </div>
    <button class="btn-danger" @click="openClosePwd">平仓所选 ({{ selectedSymbols.length }})</button>

    <PasswordConfirmDialog
      :show="showPwd"
      :title="pwdFor === 'close' ? '输入密码确认平仓' : '验证密码'"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false; pwdFor = null"
    />
  </div>
</template>

<style scoped>
/* 头部样式 */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding: 0 4px;
  position: sticky;
  top: 0;
  background: var(--color-bg-light);
  z-index: 10;
  padding-top: 12px;
  padding-bottom: 12px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}

.header-title {
  font-size: 28px;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.5px;
}

.header-icon {
  width: 44px;
  height: 44px;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--color-bg-lighter);
  cursor: pointer;
  transition: all var(--transition-normal);
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: var(--color-border);
  transform: scale(0.96);
}

/* 模式标签 */
.mode-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: var(--radius-full);
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 20px;
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-normal);
}

.mode-tag.sim {
  background: #dbeafe;
  color: var(--color-primary);
  border: 1px solid #bfdbfe;
}

.mode-tag.live {
  background: #fee2e2;
  color: var(--color-danger);
  border: 1px solid #fecaca;
}

/* 资产卡片 */
.asset-card {
  background: linear-gradient(145deg, var(--color-bg-lighter), var(--color-bg-white));
  border: 1px solid var(--color-border);
  border-radius: var(--radius-2xl);
  padding: 24px;
  margin-bottom: 20px;
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-normal);
}

.asset-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.asset-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.asset-row:last-child {
  margin-bottom: 0;
}

.asset-label {
  font-size: 14px;
  color: var(--color-text-muted);
  font-weight: 500;
}

.asset-value {
  font-size: 32px;
  font-weight: 700;
  color: var(--color-text-primary);
  letter-spacing: -0.5px;
  transition: all var(--transition-normal);
}

.asset-value.profit-positive {
  color: var(--color-danger);
}

.asset-value.profit-negative {
  color: var(--color-success);
}

/* 卡片样式 */
.card {
  background: var(--color-bg-white);
  border-radius: var(--radius-2xl);
  padding: 20px;
  margin-bottom: 20px;
  border: 1px solid var(--color-border-light);
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-normal);
}

.card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

/* 策略开关 */
.switch-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.switch-label {
  font-weight: 600;
  color: var(--color-text-primary);
  font-size: 16px;
}

.ios-switch {
  width: 56px;
  height: 32px;
  background: var(--color-border);
  border-radius: 32px;
  position: relative;
  transition: all var(--transition-normal);
  cursor: pointer;
  border: 1px solid var(--color-border);
  -webkit-tap-highlight-color: transparent;
}

.ios-switch.active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  box-shadow: 0 0 0 8px rgba(37,99,235,0.1);
}

.ios-switch::after {
  content: '';
  width: 28px;
  height: 28px;
  background: white;
  border-radius: 50%;
  position: absolute;
  top: 1px;
  left: 1px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.15);
  transition: all 0.3s;
}

.ios-switch.active::after {
  left: 25px;
  box-shadow: 0 4px 12px rgba(37,99,235,0.3);
}

/* 区域标题 */
.section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding: 0 4px;
  font-weight: 600;
  color: var(--color-text-primary);
  font-size: 16px;
}

/* 持仓列表 */
.position-list {
  max-height: 300px;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.position-item {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px 0;
  border-bottom: 1px solid var(--color-border-light);
  cursor: pointer;
  transition: all var(--transition-normal);
  -webkit-tap-highlight-color: transparent;
}

.position-item:last-child {
  border-bottom: none;
}

.position-item:active {
  background: var(--color-bg-lighter);
  border-radius: var(--radius-md);
  padding-left: 8px;
  padding-right: 8px;
}

.position-checkbox {
  width: 20px;
  height: 20px;
  accent-color: var(--color-primary);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.pos-content {
  flex: 1;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.pos-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.symbol {
  font-weight: 600;
  color: var(--color-text-primary);
  font-size: 16px;
}

.direction-tag {
  background: var(--color-bg-lighter);
  padding: 4px 12px;
  border-radius: var(--radius-full);
  font-size: 12px;
  color: var(--color-text-secondary);
  font-weight: 600;
}

.pos-detail {
  font-size: 14px;
  color: var(--color-text-muted);
}

.pos-mode-tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-full);
  font-weight: 600;
}

.pos-mode-tag.sim {
  background: #dbeafe;
  color: var(--color-primary);
}

.pos-mode-tag.live {
  background: #fee2e2;
  color: var(--color-danger);
}

.pos-pnl {
  font-weight: 600;
  font-size: 16px;
}

.pos-pnl.profit-positive {
  color: var(--color-danger);
}

.pos-pnl.profit-negative {
  color: var(--color-success);
}

.position-empty {
  text-align: center;
  padding: 40px 20px;
  color: #94a3b8;
  font-size: 14px;
}

/* 平仓按钮 */
.btn-danger {
  background: #ef4444;
  color: white;
  padding: 16px;
  border-radius: 32px;
  text-align: center;
  font-weight: 600;
  cursor: pointer;
  border: none;
  transition: all 0.2s;
  width: 100%;
  margin-top: 20px;
  font-size: 16px;
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 4px 12px rgba(239,68,68,0.2);
}

.btn-danger:active {
  background: #dc2626;
  transform: scale(0.98);
}

.btn-danger:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

/* 辅助类 */
.muted {
  color: #64748b;
  font-size: 14px;
}

/* 加载状态 */
.loading-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(255, 255, 255, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
}

.loading-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #f3f3f3;
  border-top: 4px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.loading-text {
  font-size: 16px;
  color: #64748b;
  font-weight: 500;
}

/* 错误提示 */
.error-message {
  background: #fee2e2;
  color: #dc2626;
  padding: 16px;
  border-radius: 12px;
  margin-bottom: 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border: 1px solid #fecaca;
}

.retry-button {
  background: #dc2626;
  color: white;
  border: none;
  padding: 6px 12px;
  border-radius: 20px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.2s;
}

.retry-button:active {
  background: #b91c1c;
  transform: scale(0.96);
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="checkbox"] {
    -webkit-appearance: none;
    background-color: white;
    border: 1px solid #e2e8f0;
    border-radius: 4px;
    width: 20px;
    height: 20px;
    position: relative;
  }
  
  input[type="checkbox"]:checked {
    background-color: #2563eb;
    border-color: #2563eb;
  }
  
  input[type="checkbox"]:checked::after {
    content: '✓';
    position: absolute;
    color: white;
    font-size: 14px;
    font-weight: bold;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
  }
  
  /* Improve button tap area */
  .header-icon,
  .ios-switch,
  .position-item,
  .btn-danger {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .position-list {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Improve text rendering */
  .header-title,
  .asset-value {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    margin-bottom: 16px;
  }
  
  .header-title {
    font-size: 26px;
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .mode-tag {
    padding: 6px 14px;
    font-size: 13px;
    margin-bottom: 16px;
  }
  
  .asset-card {
    padding: 20px;
    margin-bottom: 16px;
  }
  
  .asset-value {
    font-size: 28px;
  }
  
  .card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .ios-switch {
    width: 52px;
    height: 28px;
  }
  
  .ios-switch::after {
    width: 24px;
    height: 24px;
  }
  
  .ios-switch.active::after {
    left: 26px;
  }
  
  .section-title {
    margin-bottom: 12px;
    font-size: 15px;
  }
  
  .position-item {
    padding: 14px 0;
    gap: 12px;
  }
  
  .pos-left {
    gap: 8px;
  }
  
  .symbol {
    font-size: 15px;
  }
  
  .pos-pnl {
    font-size: 15px;
  }
  
  .btn-danger {
    padding: 14px;
    margin-top: 16px;
    font-size: 15px;
  }
}
</style>
