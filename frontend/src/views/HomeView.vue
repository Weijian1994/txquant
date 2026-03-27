<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, nextTick, watch, h } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, Collapse, CollapseItem, showConfirmDialog, Field } from 'vant'
import ClosePositionDialog from '../components/ClosePositionDialog.vue'
import { getAccountFuture, getAccountStock, getAccountSummary, getPositions, closePositions, getDashboardData } from '../api/user'
import { getStrategies, startAllStrategies, pauseAllStrategies } from '../api/strategy'
import { useWebSocket, buildWsUrl, WebSocketStatus } from '../composables/useWebSocket'
import { useLoading } from '../composables/useLoading'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'
import { useUserStore } from '../stores/user'

// 路由实例
const router = useRouter()

// 状态变量
const modeLabel = ref('期货模拟') // 交易模式标签
const totalAsset = ref(0) // 总资产
const todayPnl = ref(0) // 今日盈亏
const strategyStatus = ref<'running' | 'paused'>('paused') // 策略状态
const positions = ref<Array<{ symbol?: string; direction?: string; volume?: number; unrealized_pnl?: number; mode?: string; [k: string]: unknown }>>([]) // 持仓列表
const selectedKeys = ref<string[]>([]) // 选中的持仓标识 (symbol_direction)
const showPwd = ref(false) // 密码弹窗显示状态
const pwdFor = ref<'start' | 'pause' | 'close' | null>(null) // 密码验证用途
const closeVolume = ref<number | undefined>(undefined) // 要平仓的手数
const closeDirection = ref<string | undefined>(undefined) // 要平仓的方向
const showCloseDialog = ref(false) // 是否显示设计稿风格的平仓弹窗
const selectedPositionForClose = ref<any>(null) // 当前选中的平仓持仓数据
const error = ref('') // 错误信息
const wsStatus = ref<WebSocketStatus>('disconnected') // WebSocket连接状态
const positionListRef = ref<HTMLElement | null>(null) // 持仓列表引用

// 虚拟滚动相关
const itemsPerPage = ref(10) // 每页显示的持仓数量
const startIndex = ref(0) // 开始索引
const endIndex = ref(itemsPerPage.value) // 结束索引

// 加载状态管理
const { isLoading: loading, showLoading, hideLoading, withLoading } = useLoading()

// 使用user store
const userStore = useUserStore()

// 交易模式映射
const modeMap: Record<string, string> = {
  'sim': '期货模拟',
  'real': '期货实盘',
  'stock_sim': '股票模拟',
  'stock_real': '股票实盘',
}

// 交易模式标签数组
const modeTags = ref<Array<{ label: string; type: 'sim' | 'live' }>>([])

/**
 * 格式化金额
 * @param n 金额数值
 * @returns 格式化后的金额字符串
 */
function formatMoney(n: number) {
  return '¥' + n.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

/**
 * 格式化手续费
 * @param fee 手续费数值
 * @returns 格式化后的手续费字符串
 */
function formatFee(fee: number): string {
  const absFee = Math.abs(fee)
  if (absFee >= 10000) {
    return '¥' + (absFee / 10000).toFixed(2) + '万'
  }
  return '¥' + absFee.toFixed(2)
}

/**
 * 格式化盈亏
 * @param pl 盈亏数值
 * @returns 格式化后的盈亏字符串
 */
function formatPL(pl: number): string {
  const absPL = Math.abs(pl)
  const sign = pl >= 0 ? '+' : '-'
  if (absPL >= 10000) {
    return sign + (absPL / 10000).toFixed(2) + '万'
  }
  // 使用 toLocaleString 处理千分位，同时确保我们自己控制符号
  return sign + absPL.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const todayPnlText = computed(() => {
  const n = todayPnl.value
  if (n >= 0) return '+' + n.toFixed(2)
  return n.toFixed(2)
})
const todayPnlClass = computed(() => (todayPnl.value >= 0 ? 'profit-positive' : 'profit-negative'))

// 优化WebSocket连接管理
const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

let wsInstance: ReturnType<typeof useWebSocket> | null = null
let lastUpdateTs = 0 // 数据更新时间戳，防止 initData 覆盖 WebSocket 数据

function connectWebSocket() {
  if (wsInstance) {
    console.log('正在断开旧的 WebSocket 连接...')
    wsInstance.disconnect()
    wsInstance = null
  }
  
  if (!userStore.token) {
    return
  }
  
  console.log('正在建立新的 WebSocket 连接...')
  wsInstance = useWebSocket(
    wsUrl.value,
    (msg: { type?: string; data?: unknown }) => {
      if (msg?.type === 'account' && msg.data != null && typeof msg.data === 'object' && !Array.isArray(msg.data)) {
        const d = msg.data as { total_asset?: number; today_pnl?: number }
        console.log('WS Account Update:', d)
        lastUpdateTs = Date.now() // 记录 WebSocket 更新时间
        if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
        if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
      }
      if (msg?.type === 'position' && Array.isArray(msg.data)) {
        console.log('WS Position Update:', msg.data.length)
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
  
  wsInstance.connect()
}

// 监听token变化
watch(() => userStore.token, (newToken) => {
  if (newToken) {
    connectWebSocket()
  }
})

async function refreshStrategyStatus() {
  try {
    const r = await getStrategies()
    if (r.data?.code === 0 && r.data?.data?.status) {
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
    // 检查响应结构
    console.log('getPositions response:', r)
    if (r.data?.code === 0 && Array.isArray(r.data?.data)) {
      positions.value = r.data.data
    } else {
      showToast('获取持仓数据失败，请稍后重试')
      positions.value = []
    }
  } catch (error) {
    console.error('刷新持仓失败:', error)
    showToast('网络错误，无法获取持仓数据')
    positions.value = []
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
          if (r.data?.code === 0) {
            strategyStatus.value = 'running'
            showToast('操作成功')
          } else showToast(r.data?.msg || '操作失败')
        } else if (forWhat === 'pause') {
          const r = await pauseAllStrategies(password)
          if (r.data?.code === 0) {
            strategyStatus.value = 'paused'
            showToast('操作成功')
          } else showToast(r.data?.msg || '操作失败')
        }
    }, { message: '执行操作中...' })
  } catch (error) {
    console.error('策略操作失败:', error)
    showToast('操作失败')
  }
}

function togglePositionSelect(symbol: string, direction: string) {
  const key = `${symbol}_${direction}`
  const i = selectedKeys.value.indexOf(key)
  if (i >= 0) selectedKeys.value = selectedKeys.value.filter((k) => k !== key)
  else selectedKeys.value = [...selectedKeys.value, key]
}

// 展开/折叠状态
const expandedPositions = ref<string[]>([])

// 切换展开/折叠状态
function togglePositionExpand(symbol: string, direction: string) {
  const key = `${symbol}_${direction}`
  const index = expandedPositions.value.indexOf(key)
  if (index > -1) {
    expandedPositions.value.splice(index, 1)
  } else {
    expandedPositions.value.push(key)
  }
}

// 使用计算属性缓存持仓盈亏信息
const positionData = computed(() => {
  return positions.value.map(pos => {
    const pnl = pos.unrealized_pnl
    const pnlPercent = pos.pnl_percent
    
    // 格式化百分比
    let pnlPercentText = '0.00%'
    if (typeof pnlPercent === 'number') {
      pnlPercentText = pnlPercent >= 0 ? `+${pnlPercent.toFixed(2)}%` : `${pnlPercent.toFixed(2)}%`
    }

    return {
      ...pos,
      pnlText: typeof pnl === 'number' ? (pnl >= 0 ? `+${pnl.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}` : String(pnl.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ','))) : '',
      pnlClass: typeof pnl === 'number' ? (pnl >= 0 ? 'profit-positive' : 'profit-negative') : '',
      pnlPercentText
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

async function openClosePwd() {
  console.log('Open close pwd called, selectedKeys:', selectedKeys.value)
  if (selectedKeys.value.length === 0) {
    showToast('请先选择要平仓的品种')
    return
  }

  // 1. 安全校验：过滤 T+1 锁定的股票
  const lockedPositions = positions.value.filter(p => 
    selectedKeys.value.includes(`${p.symbol}_${p.direction}`) && 
    p.market === 'stock' && 
    p.is_today
  )

  if (lockedPositions.length > 0) {
    const symbols = lockedPositions.map(p => p.symbol).join(', ')
    showToast(`包含 T+1 锁定品种 (${symbols})，无法平仓`)
    // 自动取消选中锁定的品种
    selectedKeys.value = selectedKeys.value.filter(k => 
      !lockedPositions.some(p => `${p.symbol}_${p.direction}` === k)
    )
    return
  }
  
  // 2. 如果只选择了一个品种方向，显示设计稿风格的平仓弹窗
  if (selectedKeys.value.length === 1) {
    const key = selectedKeys.value[0]
    const underscoreIndex = key.lastIndexOf('_')
    const symbol = key.substring(0, underscoreIndex)
    const direction = key.substring(underscoreIndex + 1)
    
    const pos = positions.value.find(p => p.symbol === symbol && p.direction === direction)
    if (pos) {
      selectedPositionForClose.value = pos
      showCloseDialog.value = true
      return // 先显示平仓数量选择弹窗，点击“下一步”后再处理密码
    }
  }

  // 批量平仓直接进入密码验证
  closeVolume.value = undefined
  closeDirection.value = undefined
  pwdFor.value = 'close'
  showPwd.value = true
}

/**
 * 设计稿风格弹窗点击“下一步”的回调
 */
function handleCloseDialogConfirm(volume: number) {
  showCloseDialog.value = false
  closeVolume.value = volume
  closeDirection.value = selectedPositionForClose.value?.direction
  
  // 进入下一步：密码验证
  pwdFor.value = 'close'
  showPwd.value = true
}

async function onClosePwdConfirm(password: string) {
  try {
    await withLoading(async () => {
      // 提取所有选中的品种
      const symbols = selectedKeys.value.map(k => k.split('_')[0])
      const r = await closePositions(symbols, password, closeVolume.value, closeDirection.value)
      
      if (r.data?.code === 0) {
        showToast('操作成功')
        // 只有确认成功了，才关闭这两个弹框并清空状态
        showPwd.value = false
        pwdFor.value = null
        showCloseDialog.value = false
        selectedPositionForClose.value = null
        selectedKeys.value = []
        closeVolume.value = undefined
        closeDirection.value = undefined
        await refreshPositions()
      } else {
        // 确认失败（如密码错误、平仓失败等），不关闭弹框，给用户重试机会
        showToast(r.data?.msg || '操作失败')
      }
    }, { message: '正在平仓...' })
  } catch (error) {
    console.error('平仓操作异常:', error)
    showToast('平仓操作异常')
  }
}

/**
 * 密码弹窗取消回调
 */
function onPwdCancel() {
  showPwd.value = false
  
  // 如果当前是平仓流程的密码确认，取消时应该返回平仓数量选择弹窗
  if (pwdFor.value === 'close' && selectedPositionForClose.value) {
    showCloseDialog.value = true
  }
  
  pwdFor.value = null
}

async function onPwdConfirm(password: string) {
  if (pwdFor.value === 'close') await onClosePwdConfirm(password)
  else await onStrategyPwdConfirm(password)
}

async function initData() {
  error.value = ''
  
  try {
    await withLoading(async () => {
      // 使用合并接口，减少 HTTP 请求次数，显著提升加载性能
      const res = await getDashboardData()
      
      if (res.data?.code !== 0 || !res.data?.data) {
        throw new Error(res.data?.msg || '获取仪表盘数据失败')
      }
      
      const { summary, future, stock, strategies, positions: positionsData } = res.data.data
      
      // 1. 设置持仓数据
      if (Array.isArray(positionsData)) {
        positions.value = positionsData
      }
      
      // 2. 设置策略状态
      if (strategies?.status) {
        strategyStatus.value = strategies.status === 'running' ? 'running' : 'paused'
      }
      
      // 3. 设置模式标签
      modeTags.value = []
      
      // 股票账户模式
      if (stock?.mode) {
        const stockMode = stock.mode === 'real' ? 'stock_real' : 'stock_sim'
        modeTags.value.push({
          label: modeMap[stockMode] ?? '股票模拟',
          type: stockMode.includes('real') ? 'live' : 'sim'
        })
      }
      
      // 期货账户模式
      if (future?.mode) {
        const futureMode = future.mode === 'real' ? 'real' : 'sim'
        modeTags.value.push({
          label: modeMap[futureMode] ?? future.mode,
          type: futureMode === 'real' ? 'live' : 'sim'
        })
      }
      
      // 如果没有模式标签，默认添加期货模拟
      if (modeTags.value.length === 0) {
        modeTags.value.push({
          label: '期货模拟',
          type: 'sim'
        })
      }
      
      // 4. 设置账户摘要
      if (summary) {
        // 只有当没有更近的 WebSocket 更新时，才使用 HTTP 接口返回的数据
        // 或者是 WebSocket 尚未连接成功时
        const isWsLive = wsInstance && wsStatus.value === 'connected'
        const now = Date.now()
        
        if (!isWsLive || (now - lastUpdateTs > 5000)) {
          console.log('Using API summary data (WS not live or too old)')
          if (typeof summary.total_asset === 'number') totalAsset.value = summary.total_asset
          if (typeof summary.today_pnl === 'number') todayPnl.value = summary.today_pnl
        } else {
          console.log('Skipping API summary data (WS data is more recent)')
        }
      }
    })
    
    // 数据加载成功后，确保 WebSocket 已连接
    if (userStore.token && (!wsInstance || wsStatus.value !== 'connected')) {
      connectWebSocket()
    }
  } catch (err) {
    console.error('初始化数据加载失败:', err)
    error.value = '数据加载失败，请稍后重试'
    showToast('数据加载失败，请稍后重试')
  }
}

onMounted(async () => {
  // 1. 优先建立 WebSocket 连接，以便尽快接收实时行情和资产更新
  if (userStore.token) {
    connectWebSocket()
  }
  
  // 2. 初始化静态/配置数据
  await initData()
  
  // 监听网络恢复，自动刷新数据
  window.addEventListener('online', reloadPage)
  
  // 添加滚动事件监听器
  nextTick(() => {
    if (positionListRef.value) {
      positionListRef.value.addEventListener('scroll', handleScroll)
    }
  })
})

// 组件卸载时移除滚动事件监听器和WebSocket连接
onUnmounted(() => {
  window.removeEventListener('online', reloadPage)
  
  if (positionListRef.value) {
    positionListRef.value.removeEventListener('scroll', handleScroll)
  }
  // 断开WebSocket连接
  if (wsInstance) {
    wsInstance.disconnect()
  }
})

// 刷新数据
function reloadPage() {
  initData()
}

// 计算盈亏百分比
function calculatePlPercent(pos: any): string {
  const pl = pos.unrealized_pnl || 0
  
  // 获取品种规则
  const symbol = pos.symbol || ''
  
  // 提取品种前缀 (如 ag2606 -> ag)
  let prefix = symbol.toLowerCase()
  const match = symbol.match(/^([a-zA-Z]+)/)
  if (match) prefix = match[1].toLowerCase()
  
  // 特殊处理股票 (6位数字)
  const isStock = symbol.length === 6 && /^\d+$/.test(symbol)
  
  // 计算占用保证金 (或开仓市值)
  let margin = 0
  if (isStock) {
    margin = (pos.entry_price || 0) * (pos.volume || 0) * 100 // 股票按全额市值计算收益率
  } else {
    // 期货按保证金计算收益率，更符合杠杆交易直觉
    // 默认保证金率 10%-15%，这里取平均 12% 或从规则库获取
    const multiplierMap: Record<string, number> = { 'au': 1000, 'ag': 15, 'rb': 10, 'cu': 5 }
    const marginRateMap: Record<string, number> = { 'au': 0.10, 'ag': 0.12, 'rb': 0.13, 'cu': 0.10 }
    
    const multiplier = multiplierMap[prefix] || 10
    const marginRate = marginRateMap[prefix] || 0.15
    margin = (pos.entry_price || 0) * (pos.volume || 0) * multiplier * marginRate
  }
  
  if (margin === 0) return '0.00%'
  
  const percent = (pl / margin) * 100
  return percent >= 0 ? `+${percent.toFixed(2)}%` : `${percent.toFixed(2)}%`
}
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
      <button 
        class="retry-button" 
        :disabled="loading" 
        @click="reloadPage"
      >
        {{ loading ? '加载中...' : '重试' }}
      </button>
    </div>
    
    <div class="header">
      <span class="header-title">天行量化</span>
      <div class="header-right">
        <span class="ws-status" :class="wsStatus">
          <span v-if="wsStatus === 'connected'" class="ws-icon" title="WebSocket连接正常">🟢</span>
          <span v-else-if="wsStatus === 'connecting'" class="ws-icon" title="WebSocket连接中...">🔄</span>
          <span v-else-if="wsStatus === 'error'" class="ws-icon" title="WebSocket连接失败">🔴</span>
          <span v-else class="ws-icon" title="WebSocket未连接">⚪</span>
        </span>
      </div>
    </div>
    <div class="mode-tags">
      <span v-for="(tag, index) in modeTags" :key="index" class="mode-tag" :class="tag.type">
        {{ tag.label }}
      </span>
    </div>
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
    <div class="positions-section">
        <div class="positions-header">
          <div class="positions-title">📋 当前持仓</div>
          <div class="positions-count">{{ positions.length }} 笔</div>
        </div>
        <div class="positions-list" ref="positionListRef">
          <template v-if="positions.length">
            <div
              v-for="(pos, i) in visiblePositions"
              :key="`${pos.symbol}_${pos.direction}_${i}`"
              class="position-card"
              :class="{ 't1-locked': pos.market === 'stock' && pos.is_today }"
            >
              <div class="card-check">
                <input
                  v-if="!(pos.market === 'stock' && pos.is_today)"
                  type="checkbox"
                  class="position-checkbox"
                  :checked="selectedKeys.includes(`${pos.symbol}_${pos.direction}`)"
                  @change="togglePositionSelect(pos.symbol as string, pos.direction as string)"
                  @click.stop
                />
                <div v-else class="t1-lock-icon" title="今日买入，T+1 锁定中">🔒</div>
              </div>
              <div class="card-info">
                <div class="row-symbol">
                  <span class="symbol-name">{{ pos.symbol }} {{ pos.name || '' }}</span>
                  <span class="direction" :class="pos.direction === 'long' ? 'long' : 'short'">
                    {{ pos.direction === 'long' ? '多' : '空' }}
                  </span>
                  <span class="sim-tag">{{ pos.mode === 'real' ? '实盘' : '模拟' }}</span>
                  <span class="sim-tag" :style="{ background: pos.symbol?.length === 6 && /^\d+$/.test(pos.symbol) ? '#e9f0fe' : '' }">
                    {{ pos.symbol?.length === 6 && /^\d+$/.test(pos.symbol) ? '📈 股票' : '📊 期货' }}
                  </span>
                </div>
                <!-- 数据网格：开仓均价 + 持仓数量 + 最新价 + 手续费 -->
                <div class="data-grid">
                  <div class="data-item">
                    <div class="data-label">💰 开仓均价</div>
                    <div class="data-value">¥{{ (pos.entry_price ?? 0).toFixed(2) }}</div>
                  </div>
                  <div class="data-item">
                    <div class="data-label">📦 持仓数量</div>
                    <div class="data-value">{{ (pos.volume ?? 0).toLocaleString() }}{{ pos.symbol?.length === 6 && /^\d+$/.test(pos.symbol) ? '股' : '手' }}</div>
                  </div>
                  <div class="data-item">
                    <div class="data-label">📊 最新价</div>
                    <div class="data-value">¥{{ (pos.current_price ?? 0).toFixed(2) }}</div>
                  </div>
                  <div class="data-item">
                    <div class="data-label">💸 手续费</div>
                    <div class="data-value">
                      {{ formatFee(pos.fee ?? 0) }}
                      <span v-if="pos.is_today" class="today-fee-badge" title="当前包含平今仓手续费预估">平今</span>
                    </div>
                  </div>
                </div>
                <!-- 盈亏区域 -->
                <div class="profit-loss-row">
                  <div>
                    <div class="data-label" style="margin-bottom: 4px;">浮动盈亏</div>
                    <div class="pl-amount" :class="pos.pnlClass">{{ formatPL(pos.unrealized_pnl ?? 0) }}</div>
                  </div>
                  <div class="pl-percent" :class="pos.pnlClass">
                    盈亏 {{ pos.pnlPercentText }}
                  </div>
                </div>
              </div>
            </div>
          </template>
          <div v-else class="muted position-empty">暂无持仓</div>
        </div>
      </div>
    
    <button class="btn-danger close-selected-btn" @click="openClosePwd">
      平仓所选 ({{ selectedKeys.length }})
    </button>

    <PasswordConfirmDialog
      :show="showPwd"
      :title="pwdFor === 'close' ? '输入密码确认平仓' : '验证密码'"
      @confirm="onPwdConfirm"
      @cancel="onPwdCancel"
    />

    <ClosePositionDialog
      v-model:show="showCloseDialog"
      :position="selectedPositionForClose"
      @confirm="handleCloseDialogConfirm"
    />
  </div>
</template>

<style scoped>
/* 页面样式 */
.page {
  min-height: 100%;
  padding: 16px;
  background: #ffffff;
  font-family: var(--font-family);
  box-sizing: border-box;
}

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
  transition: all 0.2s ease;
  background: var(--color-bg-overlay);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  box-shadow: var(--shadow-header);
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
  padding: var(--space-md);
  padding-top: calc(var(--space-md) + var(--safe-area-inset-top));
}

.header-title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  letter-spacing: -0.5px;
  background: linear-gradient(145deg, var(--color-primary), var(--color-primary-accent));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  transition: all 0.2s ease;
}

.header-right {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.header-icon {
  font-size: var(--font-size-xl);
  color: var(--color-text-light);
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--color-bg-lighter);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.2, 0.9, 0.3, 1);
  box-shadow: var(--shadow-sm);
  -webkit-tap-highlight-color: transparent;
}

.header-icon:hover {
  background: var(--color-border);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.header-icon:active {
  background: var(--color-border-dark);
  transform: scale(0.94);
  box-shadow: var(--shadow-sm);
}

/* WebSocket状态指示器 */
.ws-status {
  position: relative;
}

.ws-icon {
  font-size: 12px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  display: inline-block;
  transition: all 0.3s ease;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.2);
    opacity: 0.8;
  }
  100% {
    transform: scale(1);
    opacity: 1;
  }
}

.ws-status.connected .ws-icon {
  color: var(--color-success);
  animation: pulse 2s infinite;
}

.ws-status.connecting .ws-icon {
  color: var(--color-warning);
  animation: spin 1s linear infinite;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.ws-status.error .ws-icon {
  color: var(--color-danger);
  animation: pulse 1s infinite;
}

.ws-status.disconnected .ws-icon {
  color: var(--color-text-muted);
  animation: none;
}

/* 模式标签容器 */
.mode-tags {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

/* 模式标签 */
.mode-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #f1f5f9;
  color: #1e293b;
  font-size: 13px;
  font-weight: 600;
  padding: 6px 14px;
  border-radius: 40px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 2px 4px rgba(0,0,0,0.02);
  transition: all 0.1s;
}

.mode-tag.sim {
  background: #eef2ff;
  color: #2563eb;
  border-color: #cbd5ff;
}

.mode-tag.live {
  background: #fef2f2;
  color: #b91c1c;
  border-color: #fecaca;
}

/* 资产卡片 */
.asset-card {
  background: linear-gradient(150deg, #ffffff, #f9fcff);
  border-radius: 32px;
  padding: 24px;
  margin-bottom: 16px;
  box-shadow: 0 12px 24px -14px rgba(37, 99, 235, 0.2), 0 0 0 1px rgba(37, 99, 235, 0.05);
  transition: box-shadow 0.3s ease, transform 0.2s ease;
  cursor: pointer;
}

.asset-card:hover {
  box-shadow: 0 16px 30px -10px rgba(37, 99, 235, 0.25);
  transform: translateY(-2px);
}

.asset-card:active {
  box-shadow: 0 20px 36px -12px rgba(37, 99, 235, 0.3);
  transform: translateY(-4px);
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
  background: #ffffff;
  border-radius: 24px;
  padding: 18px;
  margin-bottom: 20px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
  transition: box-shadow 0.3s ease, transform 0.2s ease;
}

.card:hover {
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.12);
  transform: translateY(-2px);
}

.card:active {
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.16);
  transform: translateY(-4px);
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
  background: linear-gradient(135deg, var(--color-primary), var(--color-primary-accent));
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
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.ios-switch.active::after {
  left: 25px;
  box-shadow: 0 4px 12px rgba(37,99,235,0.3);
  transform: scale(1.05);
}

.ios-switch:active::after {
  transform: scale(0.95);
}

.ios-switch.active:active::after {
  transform: translateX(24px) scale(0.95);
}

/* 区域标题 */
.section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding: 0 4px;
  font-weight: 600;
  color: var(--color-text-primary);
  font-size: 15px;
}

/* 持仓列表 */
.position-list {
  max-height: 400px;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding-right: 6px;
}

/* 持仓项目 */
.position-item {
  display: flex;
  align-items: flex-start;
  padding: 10px 0;
  border-bottom: 1px solid #f1f5f9;
}

.position-item:last-child {
  border-bottom: none;
}

.pos-content {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 0 8px;
}

.position-checkbox {
  width: 16px;
  height: 16px;
  accent-color: var(--color-primary);
  border-radius: var(--radius-sm);
  cursor: pointer;
  flex-shrink: 0;
  margin-right: 2px;
}

.symbol {
  font-weight: 600;
  color: var(--color-text-primary);
  font-size: 14px;
  flex-shrink: 1;
  min-width: 60px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.direction-tag {
  padding: 2px 4px;
  border-radius: 8px;
  font-size: 10px;
  font-weight: 500;
  flex-shrink: 0;
  transition: all 0.3s ease;
}

.direction-tag.long {
  background: rgba(220, 38, 38, 0.1);
  color: #dc2626;
  border: 1px solid rgba(220, 38, 38, 0.2);
}

.direction-tag.short {
  background: rgba(5, 150, 105, 0.1);
  color: #059669;
  border: 1px solid rgba(5, 150, 105, 0.2);
}

.pos-detail {
  font-size: 11px;
  color: var(--color-text-muted);
  flex-shrink: 0;
  margin-left: 2px;
  white-space: nowrap;
}

.pos-mode-tag {
  font-size: 10px;
  padding: 2px 4px;
  border-radius: 8px;
  font-weight: 500;
  flex-shrink: 0;
  margin-left: 2px;
}

.pos-mode-tag.sim {
  background: rgba(59, 130, 246, 0.1);
  color: #3b82f6;
  border: 1px solid rgba(59, 130, 246, 0.2);
}

.pos-mode-tag.live {
  background: rgba(220, 38, 38, 0.1);
  color: #dc2626;
  border: 1px solid rgba(220, 38, 38, 0.2);
}

.pos-pnl {
  font-weight: 600;
  font-size: 12px;
  transition: all 0.3s ease;
  white-space: nowrap;
}

.positions-section {
  margin: 0 0 20px 0;
}

.positions-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 12px;
  padding: 0 4px;
}

.positions-title {
  font-size: 18px;
  font-weight: 600;
  color: #1f2d3d;
}

.positions-count {
  background: #e4e9f0;
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 500;
  color: #3e5a76;
}

.positions-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.position-card {
  background: white;
  border-radius: 24px;
  padding: 16px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04);
  transition: all 0.2s;
  border: 1px solid #edf2f7;
  display: flex;
  gap: 12px;
}

.position-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.position-card:active {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
  transform: translateY(-2px);
}

.card-check {
  display: flex;
  align-items: flex-start;
  padding-top: 4px;
}

.card-check input {
  width: 20px;
  height: 20px;
  cursor: pointer;
  accent-color: #e85d5d;
}

.card-info {
  flex: 1;
}

.row-symbol {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}

.symbol-name {
  font-weight: 700;
  font-size: 16px;
  color: #1e2f3e;
}

.direction {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 20px;
  background: #eef2ff;
}

.direction.long {
  background: #ffeaea;
  color: #e85d5d;
}

.direction.short {
  background: #e6f7ec;
  color: #2e7d32;
}

.sim-tag {
  background: #f0f2f5;
  color: #5a6e8a;
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 12px;
  font-weight: 500;
}

.today-fee-badge {
  background: #fff1f0;
  color: #ff4d4f;
  font-size: 9px;
  padding: 1px 4px;
  border-radius: 4px;
  border: 1px solid #ffccc7;
  margin-left: 4px;
  font-weight: 500;
  vertical-align: middle;
}

.data-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px 16px;
  background: #fafcff;
  padding: 12px 12px;
  border-radius: 18px;
  margin-bottom: 12px;
}

.data-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.data-label {
  font-size: 11px;
  font-weight: 500;
  text-transform: uppercase;
  color: #7c8ba0;
  letter-spacing: 0.3px;
}

.data-value {
  font-size: 15px;
  font-weight: 600;
  color: #1e2f3e;
  word-break: break-word;
  white-space: normal;
  line-height: 1.3;
}

.profit-loss-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px solid #ecf3fa;
}

.pl-amount {
  font-weight: 700;
  font-size: 17px;
  transition: all 0.3s ease;
}

.pl-positive {
  color: #e85d5d;
}

.pl-negative {
  color: #2e9b6b;
}

.pl-percent {
  background: #f0f4fa;
  padding: 4px 12px;
  border-radius: 30px;
  font-size: 13px;
  font-weight: 500;
  transition: all 0.3s ease;
}

.pl-percent.pl-positive {
  background: #ffeaea;
  color: #e85d5d;
}

.pl-percent.pl-negative {
  background: #e6f7ef;
  color: #2e9b6b;
}

/* 展开按钮 */
.expand-btn {
  background: none;
  border: none;
  font-size: 12px;
  color: #64748b;
  cursor: pointer;
  padding: 4px;
  border-radius: 4px;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
}

.expand-btn:hover {
  background: #f1f5f9;
  color: #3b82f6;
}

.expand-btn:active {
  background: #e2e8f0;
  transform: scale(0.9);
}

/* 持仓详情 */
.position-details {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #f1f5f9;
  animation: slideDown 0.3s ease;
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.details-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.details-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.details-label {
  font-size: 11px;
  font-weight: 500;
  text-transform: uppercase;
  color: #94a3b8;
  letter-spacing: 0.3px;
}

.details-value {
  font-size: 14px;
  font-weight: 600;
  color: #1e2f3e;
  word-break: break-word;
  white-space: normal;
  line-height: 1.2;
}

/* 持仓卡片展开状态 */
.position-card.expanded {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
  transform: translateY(-2px);
}

/* 优化持仓卡片样式 */
.position-card {
  background: white;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  transition: all 0.2s ease;
  border: 1px solid #edf2f7;
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
  min-height: 200px;
  flex-shrink: 0;
  position: relative;
  overflow: hidden;
}

.position-card.t1-locked {
  background: #fcfcfc;
  border-color: #e2e8f0;
  opacity: 0.85;
}

.position-card.t1-locked::after {
  content: 'T+1 锁定';
  position: absolute;
  top: 10px;
  right: -25px;
  background: #94a3b8;
  color: white;
  font-size: 9px;
  padding: 2px 30px;
  transform: rotate(45deg);
  font-weight: 600;
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.t1-lock-icon {
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: #94a3b8;
  cursor: help;
}

/* 响应式设计 - 不同屏幕尺寸的高度调整 */
@media screen and (max-width: 480px) {
  .position-card {
    min-height: 190px;
  }
}

@media screen and (max-width: 390px) {
  .position-card {
    min-height: 180px;
  }
}

@media screen and (max-width: 360px) {
  .position-card {
    min-height: 170px;
  }
}

.position-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.position-card:active {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
  transform: translateY(-2px);
}

.position-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  min-height: 200px;
  margin-bottom: 12px; /* 与 .position-card 的 margin-bottom 一致 */
  background: white;
  border-radius: 16px;
  border: 1px solid #edf2f7; /* 与 .position-card 边框一致 */
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04); /* 与 .position-card 阴影一致 */
  color: #8a99ae;
  font-size: 14px;
  box-sizing: border-box;
  flex-shrink: 0;
}

/* 响应式设计 - 不同屏幕尺寸的高度调整 */
@media screen and (max-width: 480px) {
  .position-empty {
    height: 190px;
    min-height: 190px;
  }
}

@media screen and (max-width: 390px) {
  .position-empty {
    height: 180px;
    min-height: 180px;
    margin-bottom: 10px; /* 与 iPhone 13 下 card margin-bottom 一致 */
  }
}

@media screen and (max-width: 360px) {
  .position-empty {
    height: 170px;
    min-height: 170px;
  }
}

/* 响应式设计 */
@media (max-width: 480px) {
  .data-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
    padding: 12px;
  }
  
  .row-symbol {
    gap: 6px;
  }
  
  .symbol-name {
    font-size: 14px;
  }
  
  .direction {
    font-size: 11px;
    padding: 2px 8px;
  }
  
  .sim-tag {
    font-size: 10px;
    padding: 2px 6px;
  }
  
  .data-label {
    font-size: 10px;
  }
  
  .data-value {
    font-size: 14px;
  }
  
  .pl-amount {
    font-size: 16px;
  }
  
  .pl-percent {
    font-size: 12px;
    padding: 3px 10px;
  }
}

/* 平仓按钮 */
.btn-danger {
  background: linear-gradient(145deg, #ef4444, #b91c1c);
  color: white;
  padding: 16px;
  border-radius: 44px;
  text-align: center;
  font-weight: 600;
  font-size: 17px;
  width: 100%;
  border: none;
  cursor: pointer;
  box-shadow: 0 8px 20px -8px #ef4444b3;
  transition: all 0.15s;
  -webkit-tap-highlight-color: transparent;
}

.btn-danger:active {
  transform: scale(0.97);
  box-shadow: 0 4px 12px -6px #b91c1c;
}

.btn-danger:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
  background: #fca5a5;
}

.close-selected-btn {
  margin-top: 16px;
  margin-bottom: 30px;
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
  transition: all 0.2s;
}

.retry-button:disabled {
  background: #fca5a5;
  cursor: not-allowed;
  opacity: 0.8;
}

.retry-button:active:not(:disabled) {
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
  
  .position-card {
    margin-bottom: 10px;
  }
  
  .position-header {
    padding: 14px 16px;
  }
  
  .pos-header-left {
    gap: 8px;
  }
  
  .symbol {
    font-size: 15px;
  }
  
  .direction-tag {
    padding: 4px 10px;
    font-size: 11px;
  }
  
  .pos-detail {
    font-size: 13px;
  }
  
  .pos-pnl {
    font-size: 15px;
  }
  
  .position-body.expanded {
    padding: 14px 16px;
  }
  
  .pos-price-value {
    font-size: 14px;
  }
  
  .btn-secondary {
    padding: 6px 14px;
    font-size: 13px;
  }
  
  .btn-danger {
    padding: 16px;
    font-size: 15px;
  }
}
</style>
