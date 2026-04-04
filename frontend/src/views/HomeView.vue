<script setup lang="ts">
defineOptions({
  name: 'Home'
})

import { ref, onMounted, onUnmounted, onActivated, onDeactivated, computed, nextTick, watch, h } from 'vue'
import { showToast, showConfirmDialog } from 'vant'
import ClosePositionDialog from '../components/ClosePositionDialog.vue'
import { getPositions, closePositions, getDashboardData } from '../api/user'
import { startAllStrategies, pauseAllStrategies, getStrategies } from '../api/strategy'
import { useLoading } from '../composables/useLoading'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'
import { useUserStore } from '../stores/user'
import { useAccountStore } from '../stores/account'

// 使用 store
const userStore = useUserStore()
const accountStore = useAccountStore()

// 状态变量
const totalAsset = computed(() => accountStore.totalAsset) // 总资产
const todayPnl = computed(() => accountStore.todayPnl) // 今日盈亏
const realizedPnl = computed(() => accountStore.realizedPnl) // 已实现盈亏
const floatingPnl = computed(() => accountStore.floatingPnl) // 浮动盈亏
// 策略状态，默认值为'paused'
const strategyStatus = ref<'running' | 'paused'>('paused') // 策略状态
// 策略状态缓存，用于避免切换页面后状态被重置
let strategyStatusCache: 'running' | 'paused' | null = null
// const engineStatus = ref<'running' | 'stopped'>('stopped') // 交易引擎状态
const positions = computed(() => accountStore.positions) // 持仓列表

const showPwd = ref(false) // 密码弹窗显示状态
const pwdFor = ref<'start' | 'pause' | 'close' | null>(null) // 密码验证用途
const closeVolume = ref<number | undefined>(undefined) // 要平仓的手数
const closeDirection = ref<string | undefined>(undefined) // 要平仓的方向
const showCloseDialog = ref(false) // 是否显示设计稿风格的平仓弹窗
const selectedPositionForClose = ref<any>(null) // 当前选中的平仓持仓数据
const closeLoading = ref<Record<string, boolean>>({}) // 每个持仓的平仓按钮加载状态
const error = ref('') // 错误信息
const wsStatus = computed(() => accountStore.wsStatus) // WebSocket连接状态
const positionListRef = ref<HTMLElement | null>(null) // 持仓列表引用
// 盈亏详情弹窗显示状态
// 从localStorage读取用户偏好，默认显示密文
const saved = localStorage.getItem('showAsset')
const showAsset = ref<boolean>(saved ? JSON.parse(saved) : false)
// 初始化标志，用于防止onMounted和onActivated重复调用initData
const isInitialized = ref(false)
// 策略配置
const strategyConfig = ref<any>({ symbols: [] }) // 策略配置

// 交易时间检查
const isTradingTime = computed(() => accountStore.isTradingTime) // 从账户存储获取交易时间状态
const lastUpdateTime = ref(new Date()) // 最后更新时间

// 虚拟滚动相关
const itemsPerPage = ref(12) // 每页显示的持仓数量，增加一些缓冲区
const startIndex = ref(0) // 开始索引
const endIndex = ref(itemsPerPage.value) // 结束索引

// 加载状态管理
const { isLoading: loading, withLoading } = useLoading()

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

function connectWebSocket() {
  accountStore.connect()
}

// 监听token变化
watch(() => userStore.token, (newToken) => {
  if (newToken) {
    connectWebSocket()
  }
})

async function refreshPositions() {
  try {
    const r = await getPositions()
    // 检查响应结构
    if (r.data?.code === 0 && Array.isArray(r.data?.data)) {
        accountStore.positions.value = r.data.data
      } else {
        showToast('获取持仓数据失败，请稍后重试')
        accountStore.positions.value = []
      }
  } catch (error) {
    console.error('刷新持仓失败:', error)
    showToast('网络错误，无法获取持仓数据')
    accountStore.positions.value = []
  }
  return accountStore.positions.value
}

async function toggleStrategy() {
  if (strategyStatus.value === 'running') {
    pwdFor.value = 'pause'
    showPwd.value = true
  } else {
    // 检查策略配置
    try {
      const res = await getStrategies()
      if (res.data?.code === 0) {
        strategyConfig.value = res.data.data
        
        // 检查是否已配置品种
        if (!strategyConfig.value.symbols || strategyConfig.value.symbols.length === 0) {
          showToast('请先配置品种后再开启策略总开关')
          return
        }
        
        // 检查是否至少有一个品种的策略开关处于开启状态
        const hasEnabledSymbol = strategyConfig.value.symbols.some((symbol: any) => symbol.enabled)
        if (!hasEnabledSymbol) {
          showToast('请先开启至少一个已配置品种的策略开关')
          return
        }
        
        // 所有条件满足，显示密码弹窗
        pwdFor.value = 'start'
        showPwd.value = true
      } else {
        showToast('获取策略配置失败，请稍后重试')
      }
    } catch (error) {
      console.error('获取策略配置失败:', error)
      showToast('获取策略配置失败，请稍后重试')
    }
  }
}

// 显示盈亏详情弹窗
function showPnlDetail() {
  showConfirmDialog({
    title: '盈亏详情',
    messageAlign: 'left',
    width: '320px',
    message: h('div', { style: { textAlign: 'left', lineHeight: '1.7', fontSize: '13px' } }, [
      h('div', { style: { marginBottom: '14px' } }, [
        h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '盈亏明细'),
        h('div', { style: { marginBottom: '6px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
          h('span', { style: { color: '#475569' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 今日盈亏：'
          ]),
          h('span', { style: { fontWeight: '600', color: todayPnl.value >= 0 ? '#dc2626' : '#059669' } }, 
            showAsset ? (todayPnl.value >= 0 ? '+' + todayPnl.value.toFixed(2) : todayPnl.value.toFixed(2)) : '***'
          )
        ]),
        h('div', { style: { marginBottom: '6px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
          h('span', { style: { color: '#475569' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 已实现盈亏：'
          ]),
          h('span', { style: { fontWeight: '600', color: realizedPnl.value >= 0 ? '#dc2626' : '#059669' } }, 
            showAsset ? (realizedPnl.value >= 0 ? '+' + realizedPnl.value.toFixed(2) : realizedPnl.value.toFixed(2)) : '***'
          )
        ]),
        h('div', { style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
          h('span', { style: { color: '#475569' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 浮动盈亏：'
          ]),
          h('span', { style: { fontWeight: '600', color: floatingPnl.value >= 0 ? '#dc2626' : '#059669' } }, 
            showAsset ? (floatingPnl.value >= 0 ? '+' + floatingPnl.value.toFixed(2) : floatingPnl.value.toFixed(2)) : '***'
          )
        ])
      ]),
      h('div', { style: { marginTop: '16px', paddingTop: '14px', borderTop: '1px solid #e2e8f0' } }, [
        h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '盈亏说明'),
        h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
          ' 已实现盈亏：已平仓交易的盈亏'
        ]),
        h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
          ' 浮动盈亏：当前持仓的未实现盈亏'
        ]),
        h('div', { style: { color: '#475569' } }, [
          h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
          ' 今日盈亏 = 已实现盈亏 + 浮动盈亏'
        ])
      ])
    ]),
    confirmButtonText: '确定',
    showCancelButton: false,
    onConfirm: () => {
      // 确认操作
    }
  })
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
            // 更新缓存
            strategyStatusCache = 'running'
            showToast('操作成功')
          } else showToast(r.data?.msg || '操作失败')
        } else if (forWhat === 'pause') {
          const r = await pauseAllStrategies(password)
          if (r.data?.code === 0) {
            strategyStatus.value = 'paused'
            // 更新缓存
            strategyStatusCache = 'paused'
            showToast('操作成功')
          } else showToast(r.data?.msg || '操作失败')
        }
    }, { message: '执行操作中...' })
  } catch (error) {
    console.error('策略操作失败:', error)
    showToast('操作失败')
  }
}



// 展开/折叠状态
const expandedPositions = ref<string[]>([])

// 排序相关
const sortBy = ref<'pnl' | 'symbol' | 'none'>('none') // 排序方式
const sortOrder = ref<'asc' | 'desc'>('desc') // 排序顺序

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

// 切换排序方式
function toggleSort(by: 'pnl' | 'symbol' | 'none') {
  if (sortBy.value === by) {
    // 切换排序顺序
    sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  } else {
    // 切换排序方式，默认降序
    sortBy.value = by
    sortOrder.value = 'desc'
  }
}

// 使用计算属性缓存持仓盈亏信息
const positionData = computed(() => {
  const mappedData = positions.value.map((pos: any) => {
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

  // 排序逻辑
  if (sortBy.value === 'pnl') {
    return [...mappedData].sort((a, b) => {
      const pnlA = a.unrealized_pnl || 0
      const pnlB = b.unrealized_pnl || 0
      return sortOrder.value === 'asc' ? pnlA - pnlB : pnlB - pnlA
    })
  } else if (sortBy.value === 'symbol') {
    return [...mappedData].sort((a, b) => {
      const symbolA = a.symbol || ''
      const symbolB = b.symbol || ''
      return sortOrder.value === 'asc' ? symbolA.localeCompare(symbolB) : symbolB.localeCompare(symbolA)
    })
  }

  return mappedData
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
  
  // 当滚动到30%时加载更多，增加缓冲区
  if (scrollRatio > 0.3 && endIndex.value < positionData.value.length) {
    startIndex.value = Math.max(0, endIndex.value - Math.floor(itemsPerPage.value / 3))
    endIndex.value = Math.min(positionData.value.length, endIndex.value + Math.floor(itemsPerPage.value / 2))
  }
  // 当滚动到顶部时减少显示数量
  if (scrollRatio < 0.1 && startIndex.value > 0) {
    startIndex.value = Math.max(0, startIndex.value - Math.floor(itemsPerPage.value / 2))
    endIndex.value = Math.min(positionData.value.length, startIndex.value + itemsPerPage.value)
  }
}

// 打开平仓弹窗
function openCloseDialog(position: any) {
  // 检查是否是 T+1 锁定的股票
  if (position.market === 'stock' && position.is_today) {
    showToast('今日买入，T+1 锁定中，无法平仓')
    return
  }
  
  const key = `${position.symbol}_${position.direction}`
  closeLoading.value[key] = true
  
  // 模拟异步操作，实际项目中可能需要先获取一些数据
  setTimeout(() => {
    selectedPositionForClose.value = position
    showCloseDialog.value = true
    closeLoading.value[key] = false
  }, 300)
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
      // 使用选中的持仓数据
      if (!selectedPositionForClose.value) {
        showToast('请选择要平仓的持仓')
        return
      }
      
      const symbols = [selectedPositionForClose.value.symbol]
      console.log('平仓品种:', symbols)
      console.log('平仓手数:', closeVolume.value)
      console.log('平仓方向:', closeDirection.value)
      
      const r = await closePositions(symbols, password, closeVolume.value, closeDirection.value)
      
      if (r.data?.code === 0) {
        showToast('操作成功')
        // 只有确认成功了，才关闭这两个弹框并清空状态
        showPwd.value = false
        pwdFor.value = null
        showCloseDialog.value = false
        selectedPositionForClose.value = null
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
        accountStore.positions.value = positionsData
      }
      
      // 2. 设置策略状态
      // 如果有缓存的状态，使用缓存的状态，避免切换页面后状态被重置
      if (strategyStatusCache) {
        strategyStatus.value = strategyStatusCache
      } else if (strategies?.status) {
        // 总是从服务器获取最新状态，确保不同设备间状态一致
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
        accountStore.updateFromApi(summary)
      }
    })
    
    // 数据加载成功后，确保 WebSocket 已连接
    if (userStore.token && wsStatus.value !== 'connected') {
      connectWebSocket()
    }
  } catch (err) {
    console.error('初始化数据加载失败:', err)
    error.value = '数据加载失败，请稍后重试'
    showToast('数据加载失败，请稍后重试')
  }
}

onMounted(async () => {
  // 初始化数据
  await initData()
  // 设置初始化标志
  isInitialized.value = true
  
  // 开始自动刷新
  startAutoRefresh()
  // 开始数据一致性检查
  startConsistencyCheck()
  
  // 监听网络恢复，自动刷新数据
  window.addEventListener('online', reloadPage)
  
  // 添加滚动事件监听器
  nextTick(() => {
    if (positionListRef.value) {
      positionListRef.value.addEventListener('scroll', handleScroll)
    }
  })
})

// 组件激活时重新连接WebSocket和刷新数据
onActivated(async () => {
  // 重新连接WebSocket
  if (userStore.token) {
    connectWebSocket()
  }
  // 只有在初始化后才刷新数据，避免与onMounted重复调用
  if (isInitialized.value) {
    await initData()
  }
  
  // 重新添加滚动事件监听器
  nextTick(() => {
    if (positionListRef.value) {
      positionListRef.value.addEventListener('scroll', handleScroll)
    }
  })
})

// 组件失活时清理资源
onDeactivated(() => {
  window.removeEventListener('online', reloadPage)
  
  if (positionListRef.value) {
    positionListRef.value.removeEventListener('scroll', handleScroll)
  }
})

// 组件卸载时的清理
onUnmounted(() => {
  // 停止自动刷新
  stopAutoRefresh()
  // 停止数据一致性检查
  stopConsistencyCheck()
  // 这里可以添加真正需要在组件完全卸载时执行的逻辑
})

// 刷新数据
function reloadPage() {
  initData()
}

// 定时刷新数据，确保数据一致性
let refreshTimer: ReturnType<typeof setInterval> | null = null

function startAutoRefresh() {
  // 清除旧的定时器
  if (refreshTimer) {
    clearInterval(refreshTimer)
  }
  
  // 每30秒刷新一次数据，确保即使WebSocket连接失败也能获取最新数据
  refreshTimer = setInterval(() => {
    // 只有在WebSocket连接失败时才刷新，避免重复请求
    if (wsStatus.value !== 'connected') {
      console.log('WebSocket连接失败，自动刷新数据')
      initData()
    }
  }, 30000)
}

function stopAutoRefresh() {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}

// 数据一致性检查
let consistencyCheckTimer: ReturnType<typeof setInterval> | null = null

function startConsistencyCheck() {
  // 清除旧的定时器
  if (consistencyCheckTimer) {
    clearInterval(consistencyCheckTimer)
  }
  
  // 每60秒检查一次数据一致性
  consistencyCheckTimer = setInterval(async () => {
    try {
      // 获取最新的仪表盘数据
      const res = await getDashboardData()
      if (res.data?.code === 0 && res.data?.data) {
        const { summary } = res.data.data
        
        // 检查总资产和今日盈亏是否一致
        if (summary && (summary.total_asset !== accountStore.totalAsset || summary.today_pnl !== accountStore.todayPnl)) {
          console.log('数据不一致，刷新数据')
          console.log('前端数据:', { totalAsset: accountStore.totalAsset, todayPnl: accountStore.todayPnl })
          console.log('后端数据:', { totalAsset: summary.total_asset, todayPnl: summary.today_pnl })
          initData()
        }
      }
    } catch (error) {
      console.error('数据一致性检查失败:', error)
    }
  }, 60000)
}

function stopConsistencyCheck() {
  if (consistencyCheckTimer) {
    clearInterval(consistencyCheckTimer)
    consistencyCheckTimer = null
  }
}

// 切换资产显示状态
function toggleAssetVisibility() {
  showAsset.value = !showAsset.value
  // 持久化到localStorage
  localStorage.setItem('showAsset', JSON.stringify(showAsset.value))
}

// 格式化时间
function formatTime(date: Date) {
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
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
      <div class="asset-header">
        <h3 class="asset-title">账户资产</h3>
        <button class="asset-toggle-btn" @click="toggleAssetVisibility" :title="showAsset ? '隐藏资产' : '显示资产'">
          <svg v-if="showAsset" class="toggle-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"></path><circle cx="12" cy="12" r="3"></circle></svg>
          <svg v-else class="toggle-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"></path><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"></path><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"></path><line x1="2" x2="22" y1="2" y2="22"></line></svg>
        </button>
      </div>
      <div class="asset-row">
        <span class="asset-label">总资产</span>
        <transition name="fade" mode="out-in">
          <span key="total" class="asset-value total-value">{{ showAsset ? formatMoney(totalAsset) : '***' }}</span>
        </transition>
      </div>
      <div class="asset-row">
        <span class="asset-label">今日盈亏</span>
        <div class="asset-value-container">
          <div class="pnl-with-info">
            <transition name="fade" mode="out-in">
              <span key="pnl" class="asset-value" :class="todayPnlClass">{{ showAsset ? todayPnlText : '***' }}</span>
            </transition>
            <div class="pnl-info">
              <span class="non-trading-tip" v-if="!isTradingTime && showAsset">非交易时间</span>
            </div>
          </div>
          <button class="pnl-detail-btn" @click="showPnlDetail()" title="查看盈亏详情">
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>
          </button>
        </div>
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
          <div class="positions-controls">
            <div class="positions-count">{{ positions.length }} 笔</div>
            <div class="sort-controls">
              <button 
                class="sort-btn" 
                :class="{ active: sortBy === 'pnl' }"
                @click="toggleSort('pnl')"
              >
                <span>盈亏</span>
                <span v-if="sortBy === 'pnl'" class="arrow">{{ sortOrder === 'asc' ? '↑' : '↓' }}</span>
              </button>
              <button 
                class="sort-btn" 
                :class="{ active: sortBy === 'symbol' }"
                @click="toggleSort('symbol')"
              >
                <span>名称</span>
                <span v-if="sortBy === 'symbol'" class="arrow">{{ sortOrder === 'asc' ? '↑' : '↓' }}</span>
              </button>
            </div>
          </div>
        </div>
        <div class="positions-list" ref="positionListRef">
          <template v-if="positions.length">
            <div
              v-for="(pos, i) in visiblePositions"
              :key="`${pos.symbol}_${pos.direction}_${i}`"
              class="position-card"
              :class="{ 't1-locked': pos.market === 'stock' && pos.is_today, 'expanded': expandedPositions.includes(`${pos.symbol}_${pos.direction}`) }"
              @click="togglePositionExpand(pos.symbol as string, pos.direction as string)"
            >
              <div class="card-check">
                <button
                  v-if="!(pos.market === 'stock' && pos.is_today)"
                  class="close-btn"
                  @click.stop="openCloseDialog(pos)"
                  :disabled="closeLoading[`${pos.symbol}_${pos.direction}`]"
                >
                  <span v-if="!closeLoading[`${pos.symbol}_${pos.direction}`]">平仓</span>
                  <span v-else class="loading-spinner-sm"></span>
                </button>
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
                  <span v-if="pos.delivery_info && (pos.delivery_info.should_close || pos.delivery_info.should_adjust || pos.delivery_info.is_warning)" 
                        class="delivery-warning" 
                        :class="{
                          'critical': pos.delivery_info.should_close,
                          'warning': pos.delivery_info.is_warning && !pos.delivery_info.should_close
                        }"
                        :title="pos.delivery_info.close_reason || pos.delivery_info.adjust_reason || `交割月倒计时: ${pos.delivery_info.warning_days}天`">
                    ⚠️
                  </span>
                  <span class="expand-icon" :class="{ 'rotated': expandedPositions.includes(`${pos.symbol}_${pos.direction}`) }">▼</span>
                </div>
                <!-- 核心信息：盈亏 -->
                <div class="profit-loss-row">
                  <div>
                    <div class="data-label" style="margin-bottom: 4px;">浮动盈亏</div>
                    <div class="pl-amount" :class="pos.pnlClass">{{ showAsset ? formatPL(pos.unrealized_pnl ?? 0) : '***' }}</div>
                  </div>
                  <div class="pl-percent" :class="pos.pnlClass">
                    盈亏 {{ showAsset ? pos.pnlPercentText : '***' }}
                  </div>
                </div>
                <!-- 详细信息：默认隐藏 -->
                <div class="position-details" v-if="expandedPositions.includes(`${pos.symbol}_${pos.direction}`)">
                  <!-- 数据网格：开仓均价 + 持仓数量 + 最新价 + 手续费 -->
                  <div class="data-grid">
                    <div class="data-item">
                      <div class="data-label">💰 开仓均价</div>
                      <div class="data-value">{{ showAsset ? '¥' + (pos.entry_price ?? 0).toFixed(2) : '***' }}</div>
                    </div>
                    <div class="data-item">
                      <div class="data-label">📦 持仓数量</div>
                      <div class="data-value">{{ (pos.volume ?? 0).toLocaleString() }}{{ pos.symbol?.length === 6 && /^\d+$/.test(pos.symbol) ? '股' : '手' }}</div>
                    </div>
                    <div class="data-item">
                      <div class="data-label">📊 最新价</div>
                      <div class="data-value">{{ showAsset ? '¥' + (pos.current_price ?? 0).toFixed(2) : '***' }}</div>
                    </div>
                    <div class="data-item">
                      <div class="data-label">💸 手续费</div>
                      <div class="data-value">
                        {{ showAsset ? formatFee(pos.fee ?? 0) : '***' }}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </template>
          <div v-else class="muted position-empty">暂无持仓</div>
        </div>
      </div>
    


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
  padding: 12px;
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
  margin-bottom: 10px;
  flex-wrap: wrap;
}

/* 模式标签 */
.mode-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: #f1f5f9;
  color: #1e293b;
  font-size: 12px;
  font-weight: 600;
  padding: 3px 10px;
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
  border-radius: 20px;
  padding: 14px;
  margin-bottom: 10px;
  box-shadow: 0 6px 12px -8px rgba(37, 99, 235, 0.2), 0 0 0 1px rgba(37, 99, 235, 0.05);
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
  margin-bottom: 10px;
}

.asset-row:last-child {
  margin-bottom: 0;
}

.asset-label {
  font-size: 15px;
  color: var(--color-text-muted);
  font-weight: 500;
}

.asset-value,
.asset-value.total-value,
.asset-value.profit-positive,
.asset-value.profit-negative {
  font-weight: 700 !important;
  line-height: 1.2;
}

.asset-value {
  font-size: 24px;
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

/* 资产卡片头部 */
.asset-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(37, 99, 235, 0.1);
}

.asset-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 0;
}

/* 资产切换按钮 */
.asset-toggle-btn {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.1), rgba(37, 99, 235, 0.05));
  border: 1px solid rgba(37, 99, 235, 0.2);
  border-radius: 50%;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
  -webkit-tap-highlight-color: transparent;
  color: var(--color-primary);
}

.asset-toggle-btn:hover {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.15), rgba(37, 99, 235, 0.1));
  transform: scale(1.05);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.asset-toggle-btn:active {
  transform: scale(0.95);
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.15);
}

.toggle-icon {
  transition: all 0.3s ease;
  stroke: var(--color-primary);
}

/* 过渡动画 */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: scale(0.95);
}

/* 确保资产卡片相对定位 */
.asset-card {
  position: relative;
}

/* 卡片样式 */
.card {
  background: #ffffff;
  border-radius: 20px;
  padding: 14px;
  margin-bottom: 10px;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.06);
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
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid #f1f5f9;
}

.position-item:last-child {
  border-bottom: none;
}

.pos-content {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 0 10px;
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
  font-weight: 700;
  color: var(--color-text-primary);
  font-size: 15px;
  flex-shrink: 1;
  min-width: 70px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.direction-tag {
  padding: 3px 6px;
  border-radius: 10px;
  font-size: 11px;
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

/* 交割月提醒样式 */
.delivery-warning {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 6px;
  font-weight: 600;
  flex-shrink: 0;
  margin-left: 4px;
  cursor: help;
  animation: pulse-warning 2s infinite;
}

.delivery-warning.critical {
  background: rgba(220, 38, 38, 0.15);
  color: #dc2626;
  border: 1px solid rgba(220, 38, 38, 0.3);
}

.delivery-warning.warning {
  background: rgba(245, 158, 11, 0.15);
  color: #f59e0b;
  border: 1px solid rgba(245, 158, 11, 0.3);
}

@keyframes pulse-warning {
  0%, 100% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.1);
    opacity: 0.8;
  }
}

.pos-pnl {
  font-weight: 600;
  font-size: 12px;
  transition: all 0.3s ease;
  white-space: nowrap;
}

.positions-section {
  margin: 0 0 12px 0;
}

.positions-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
  padding: 0 4px;
  flex-wrap: nowrap;
  gap: 8px;
}

.positions-title {
  font-size: 17px;
  font-weight: 600;
  color: #1f2d3d;
  white-space: nowrap;
}

.positions-controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
}

.positions-count {
  background: #e4e9f0;
  padding: 4px 10px;
  border-radius: 16px;
  font-size: 12px;
  font-weight: 500;
  color: #3e5a76;
  white-space: nowrap;
}

.sort-controls {
  display: flex;
  gap: 2px;
}

.sort-btn {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  padding: 0 10px;
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 24px;
  white-space: nowrap;
  position: relative;
}

.sort-btn span {
  display: inline-block;
  vertical-align: middle;
  line-height: 1;
}

.sort-btn .arrow {
  font-size: 10px;
  display: inline-block;
  vertical-align: middle;
  margin-left: 4px;
  line-height: 1;
  position: relative;
  top: -1px;
}

.sort-btn:hover {
  background: #e2e8f0;
  color: #334155;
}

.sort-btn.active {
  background: #3b82f6;
  color: white;
  border-color: #3b82f6;
}

.sort-btn:active {
  transform: scale(0.95);
}

.positions-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 240px;
  /* 在大屏幕上使用双列布局 */
  @media (min-width: 768px) {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
  }
  /* 在更大屏幕上使用三列布局 */
  @media (min-width: 1024px) {
    grid-template-columns: repeat(3, 1fr);
  }
}

.position-card {
  background: white;
  border-radius: 12px;
  padding: 12px;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05);
  transition: all 0.3s ease;
  border: 1px solid #f0f4f8;
  position: relative;
  cursor: pointer;
  overflow: hidden;
  /* 自适应高度，根据内容调整 */
  display: flex;
  flex-direction: column;
  /* 确保卡片在网格布局中正常显示 */
  flex-shrink: 0;
  /* 设置最小高度，确保卡片外观整齐 */
  min-height: 100px;
}

.position-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.position-card:active {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
  transform: translateY(-2px);
}

.position-card.expanded {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.1);
}

.position-details {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #ecf3fa;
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

.card-check {
  display: flex;
  align-items: center;
  padding-top: 0;
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 10;
}

.card-check input {
  width: 20px;
  height: 20px;
  cursor: pointer;
  accent-color: #e85d5d;
}

.close-btn {
  padding: 4px 8px;
  background: #ef4444;
  color: white;
  border: none;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  transition: background 0.2s;
  width: 48px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 500;
}

.close-btn:hover {
  background: #dc2626;
}

.close-btn:active {
  background: #b91c1c;
  transform: scale(0.95);
}

.close-btn:disabled {
  background: #f0f2f5 !important;
  color: #5a6e8a !important;
  cursor: not-allowed;
  pointer-events: none;
  opacity: 1 !important;
  font-weight: 500 !important;
}



.card-info {
  width: 100%;
}

.row-symbol {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  padding-right: 24px; /* 为右上角的复选框留出空间 */
  /* 在小屏幕上调整间距 */
  @media (max-width: 480px) {
    gap: 4px;
  }
}

.expand-icon {
  font-size: 12px;
  color: #64748b;
  transition: transform 0.3s ease;
  margin-left: 8px;
  cursor: pointer;
  padding: 2px;
  border-radius: 4px;
  transition: all 0.2s ease;
}

.expand-icon:hover {
  background: #f1f5f9;
  color: #334155;
}

.expand-icon.rotated {
  transform: rotate(180deg);
}

.symbol-name {
  font-weight: 700;
  font-size: 20px;
  color: #1e2f3e;
  letter-spacing: -0.5px;
  display: inline-flex;
  align-items: center;
}

.direction {
  font-size: 12px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 16px;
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
  font-size: 11px;
  padding: 3px 8px;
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
  gap: 8px;
  background: #f8fafc;
  padding: 8px;
  border-radius: 8px;
  margin-top: 8px;
  border: 1px solid #e2e8f0;
}

.data-item {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.data-label {
  font-size: 11px;
  font-weight: 500;
  text-transform: uppercase;
  color: #7c8ba0;
  letter-spacing: 0.2px;
}

.data-value {
  font-size: 16px;
  font-weight: 600;
  color: #1e2f3e;
  word-break: break-word;
  white-space: normal;
  line-height: 1.2;
}

.profit-loss-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.pl-amount {
  font-weight: 700;
  font-size: 18px;
  transition: all 0.3s ease;
}

.pl-positive {
  color: #e85d5d;
}

.pl-negative {
  color: #2e9b6b;
}

.pl-percent {
  background: #f1f5f9;
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 500;
  transition: all 0.3s ease;
  border: 1px solid #e2e8f0;
}

.pl-percent.pl-positive {
  background: #ffeaea;
  color: #e85d5d;
  border-color: #fecaca;
}

.pl-percent.pl-negative {
  background: #e6f7ef;
  color: #2e9b6b;
  border-color: #bbf7d0;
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
  padding: 18px;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  transition: all 0.2s ease;
  border: 1px solid #edf2f7;
  display: flex;
  gap: 12px;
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
    min-height: 120px;
  }
}

@media screen and (max-width: 360px) {
  .position-card {
    min-height: 110px;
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
  padding: 40px 20px;
  margin-bottom: 6px; /* 与 .position-card 的 margin-bottom 一致 */
  background: white;
  border-radius: 12px;
  border: 1px solid #f0f4f8; /* 与 .position-card 边框一致 */
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05); /* 与 .position-card 阴影一致 */
  color: #8a99ae;
  font-size: 14px;
  box-sizing: border-box;
  flex-shrink: 0;
  min-height: 240px;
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
    font-size: 18px;
    font-weight: 700;
    letter-spacing: -0.5px;
    display: inline-flex;
    align-items: center;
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
  margin-top: 2px;
  margin-bottom: 4px;
}

/* 辅助类 */
.muted {
  color: #64748b;
  font-size: 14px;
}



/* 盈亏详情按钮样式 */
.asset-value-container {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pnl-with-info {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
}

.pnl-info {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  color: #94a3b8;
}

.non-trading-tip {
  color: #f59e0b;
  font-weight: 600;
  background: rgba(245, 158, 11, 0.15);
  padding: 1px 6px;
  border-radius: 8px;
  font-size: 8px;
  border: 1px solid rgba(245, 158, 11, 0.2);
}

.pnl-detail-btn {
  background: #f3f4f6;
  border: 1px solid #e5e7eb;
  border-radius: 50%;
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  color: #6b7280;
  flex-shrink: 0;
}

.pnl-detail-btn:hover {
  background: #e5e7eb;
  transform: scale(1.05);
}

.pnl-detail-btn:active {
  transform: scale(0.95);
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

.loading-text {
  font-size: 16px;
  color: #64748b;
  font-weight: 500;
}

/* 错误提示 */
.error-message {
  background: #fee2e2;
  color: #dc2626;
  padding: 8px 12px;
  border-radius: 10px;
  margin-bottom: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border: 1px solid #fecaca;
  min-height: 40px;
}

.retry-button {
  background: #dc2626;
  color: white;
  border: none;
  padding: 4px 10px;
  border-radius: 16px;
  font-size: 12px;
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
    margin-bottom: 6px;
  }
  
  .asset-card {
    padding: 14px;
    margin-bottom: 10px;
  }

  .asset-title {
    font-size: 16px;
  }

  .asset-value,
  .asset-value.total-value,
  .asset-value.profit-positive,
  .asset-value.profit-negative {
    font-size: 20px !important;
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
